"""Band-specific transient peaks with silence rejection and subdivision alignment."""
import numpy as np
from .audio import RATE

def detect(x,step):
    return quantize(raw_hits(x),step)

def raw_hits(x):
    """Sample index, MIDI pitch and confidence before any grid correction."""
    if not len(x) or np.max(np.abs(x))<.002: return []
    hop=80
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,256),512)[::hop]
    window=np.hanning(512)
    bands=[]
    for j in range(0,len(frames),512):
        mag=np.abs(np.fft.rfft(frames[j:j+512]*window))
        bands.append(np.stack([np.linalg.norm(mag[:,a:b],axis=1)
                               for a,b in [(1,5),(5,12),(12,65),(65,155),(155,250)]],axis=1))
    levels=np.concatenate(bands)
    # Compare each attack to the preceding 40 ms, rather than to the kick volume.
    prev=np.pad(levels,((8,0),(0,0)))
    background=np.minimum.reduce([prev[k:k+len(levels)] for k in (0,2,4)])
    diff=np.maximum(levels-background,0)
    scale=np.maximum(np.percentile(diff,99.5,axis=0),diff.max(axis=0)*.2)
    gate=np.maximum(scale*np.array([.26,.25,.24,.22,.20]),.22)
    events=[]
    for band in [0,2,4]:
        y=diff[:,band]
        local=np.maximum.reduce([np.roll(y,k) for k in range(-5,6)])
        last=-100
        for j in np.flatnonzero((y>=local)&(y>gate[band])):
            if j-last<11:
                # Accept a fast repeat only after a clear dip in the band.
                if j-last<7 or y[last:j].min()>.25*min(y[last],y[j]): continue
            a,b,c,d,e=np.max(diff[max(0,j-4):j+5],axis=0)
            if band==0:
                if a<max(.52*b,1.2*c): continue
                pitch=36
            elif band==2:
                if c<.12*a or c<.35*e or (b<.35*gate[1] and d<gate[3]): continue
                pitch=38
            else:
                # Avoid counting the broadband tail of a snare as a hat.
                if c>gate[2] and e<1.55*c and b>gate[1]: continue
                if e<.28*d: continue
                pitch=42
            last=j
            events.append((j*hop,pitch,float(y[j]/gate[band])))
    return classify_kit(x,events)


def classify_kit(x,events):
    """Require a falling resonant body for toms and a long metallic tail for cymbals."""
    if len(x)<2048: return events
    frames=np.lib.stride_tricks.sliding_window_view(x,512)[::160]
    power=np.mean(frames**2,axis=1)
    rise=power-np.pad(power,(4,0))[:-4]
    peaks=np.lib.stride_tricks.sliding_window_view(np.pad(rise,5),11).max(1)
    gate=max(1e-6,.025*rise.max())
    result=list(events)
    hat_times=np.sort([s for s,p,_ in events if p==42])
    for j in np.flatnonzero((rise==peaks)&(rise>gate)):
        t=int(j*160)
        if t+1920>len(x): continue
        early,late=[abs(np.fft.rfft(x[t+k:t+k+960]*np.hanning(960),4096))
                    for k in (0,960)]
        a,b=[int(np.argmax(y[18:65])+18) for y in (early,late)]
        hz=b*RATE/4096
        if (82<=hz<=215 and early[a]>.72*early[:65].max() and 2<=a-b<=9 and
            late[b]>.14*early[a] and late[b]>.5 and
            late[b]>.6*late[:100].max() and
            np.linalg.norm(late[b-4:b+5])>.58*np.linalg.norm(late)):
            pitch=41 if hz<105 else 45 if hz<140 else 47 if hz<170 else 50
            # Band strength and resonance decay have different units. Require
            # a separate bass peak with a valley, not just the tom's skirt.
            low=int(np.argmax(early[9:19]))+9
            ratio=early[low]/early[a]
            separate=(a-low>=9 and early[low-1]<early[low]>early[low+1]
                      and early[low:a].min()<.45*min(early[low],early[a]))
            dual=separate and ratio>=.65 and late[low]<.45*early[low]
            kick=any(p==36 and abs(s-t)<800 for s,p,_ in result)
            prefer_kick=kick and not dual and ratio>1 and late[b]<.32*early[low]
            if not dual and not prefer_kick:
                result=[e for e in result if not (e[1]==36 and abs(e[0]-t)<800)]
            if np.linalg.norm(early[100:500])<.06*np.linalg.norm(early):
                result=[e for e in result if not (e[1]==38 and abs(e[0]-t)<800)]
            if not prefer_kick:
                result.append((t,pitch,float(late[b]/early[a])))
        if t+4800>len(x): continue
        # A tight hat roll can mimic a sustained broadband crash tail.
        nearby=hat_times[hat_times.searchsorted(t-320):hat_times.searchsorted(t+3840)]
        if len(nearby)>=4 and np.all(np.diff(nearby)<=.075*RATE): continue
        tail=abs(np.fft.rfft(x[t+3200:t+4800]*np.hanning(1600)))
        metal=tail[240:750]
        if (np.linalg.norm(metal)<.7*np.linalg.norm(tail) or
            np.linalg.norm(metal)<.24*np.linalg.norm(early[610:1920]) or
            np.linalg.norm(early[610:1920])<.5*np.linalg.norm(early)): continue
        # Reject a later, unrelated attack across a gap.
        levels=[np.linalg.norm(np.fft.rfft(x[t+k:t+k+480]*np.hanning(480))[72:225])
                for k in range(0,3841,480)]
        if min(levels)<.10*max(levels) or max(levels[3:])>1.2*max(levels[:3]): continue
        crest=metal.max()/np.linalg.norm(metal)
        freq=(metal.argmax()+240)*10
        middle=abs(np.fft.rfft(x[t+1600:t+3200]*np.hanning(1600)))
        sustained=abs((middle[240:750].argmax()+240)*10-freq)<=30
        if sustained and crest>.36 and freq<5200 and early[round(freq*4096/RATE)]>.25*early.max():
            pitch=51
        elif crest<.16 and np.linalg.norm(metal[:160])>.4*np.linalg.norm(metal):
            pitch=49
        else: continue
        result=[e for e in result if not (e[1]==42 and abs(e[0]-t)<800)]
        result.append((t,pitch,float(np.linalg.norm(metal))))
    return result

def high_attacks(x,rate):
    """Independent 8–15 kHz attack evidence, in native samples."""
    if rate<32000 or not len(x): return []
    hop=round(rate*.005)
    size=4*hop
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,size//2),size)[::hop]
    bands=[]
    for start in range(0,len(frames),512):
        mag=np.abs(np.fft.rfft(frames[start:start+512]*np.hanning(size)))/size
        bands.append(np.stack([np.linalg.norm(mag[:,a:b],axis=1)
                               for a,b in [(4,40),(60,140),(160,300)]],axis=1))
    mid,upper,high=np.concatenate(bands).T
    prior=np.pad(high,(6,0))
    flux=high-np.maximum(prior[:-6],prior[2:-4])
    gate=max(.00035,np.percentile(flux,99.5)*.24)
    peaks=np.lib.stride_tricks.sliding_window_view(np.pad(flux,5),11).max(axis=1)
    return [(int(i*hop),float(flux[i]/gate)) for i in np.flatnonzero(
        (flux==peaks)&(flux>gate)&(flux>.55*high)&(high>.65*mid)&(high>1.6*upper)) if i*hop<len(x)]


def supplement(events,evidence,rate):
    hats=[t for t,p,w in events if p in (42,49,51)]
    result=list(events)
    for sample,strength in sorted(evidence,key=lambda e:-e[1]):
        t=round(sample*RATE/rate)
        if all(abs(t-other)>=.055*RATE for other in hats):
            result.append((t,42,strength))
            hats.append(t)
    return result


def grid_shift(events,tick):
    """Shared 16th-note phase, in the same units as the input timestamps."""
    if not events: return 0.
    phase=np.average([np.exp(2j*np.pi*t/tick) for t,_,_ in events],weights=[w for _,_,w in events])
    return float(np.angle(phase)*tick/(2*np.pi)) if abs(phase)>.45 else 0.


def grid(events,step,align=True):
    """Refine only stable same-instrument runs, leaving other hits on sixteenths."""
    if not events: return 4,[]
    tick=step/2
    shift=grid_shift(events,tick) if align else 0.
    positions=[max(0.,(t-shift)/tick) for t,_,_ in events]
    coarse=[round(v) for v in positions]
    fine=[2*i for i in coarse]
    by_pitch={}
    for i,(_,p,_) in enumerate(events):
        by_pitch.setdefault(p,[]).append(i)
    for indices in by_pitch.values():
        indices.sort(key=positions.__getitem__)
        for run in zip(indices,indices[1:],indices[2:]):
            v=[positions[i]*2 for i in run]
            start=round(v[0])
            if all(abs(t-start-j)<=.20+1e-9 for j,t in enumerate(v)):
                for j,i in enumerate(run): fine[i]=start+j
    confirmed={i for i in fine if i%2}
    if not confirmed: return 4,coarse
    # Keep a simultaneous accent with the roll without moving loose hits.
    for i,v in enumerate(positions):
        nearest=round(2*v)
        if nearest in confirmed and abs(2*v-nearest)<=.20+1e-9:
            fine[i]=nearest
    return 8,fine


def space_hits(notes,beat):
    """Percussion has no measured releases. Fill up to the next hit or beat."""
    for i,n in enumerate(notes):
        span=beat-n['t']%beat
        if i+1<len(notes): span=min(span,notes[i+1]['t']-n['t'])
        n['d']=span
    return notes


def project(events,step,adaptive=True):
    beat,ticks=grid(events,step)
    if not adaptive and beat==8:
        beat,ticks=4,[round(i/2) for i in ticks]
    hits={}
    for i,(sample,p,_) in zip(ticks,events):
        hits.setdefault(i,{}).setdefault(p,[]).append(sample)
    notes=[]
    for t,group in sorted(hits.items()):
        ps=set(group)
        # Wider grid collisions did not pass the simultaneous spectral test.
        if 36 in ps and ps & {41,45}:
            if not any(abs(a-b)<800 for a in group[36] for p in ps & {41,45} for b in group[p]):
                ps.remove(36)
        notes.append(dict(t=t,p=min(ps),extra=sorted(ps)[1:]))
    return beat,space_hits(notes,beat)


def quantize(events,step):
    # Legacy callers interpret all positions in sixteenths.
    return project(events,step,adaptive=False)[1]

