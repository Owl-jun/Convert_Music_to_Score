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
            if j-last<11: continue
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
            # A tonal resonance alone cannot establish a simultaneous snare or kick.
            if early[:18].max()<.55*early[a]:
                result=[e for e in result if not (e[1]==36 and abs(e[0]-t)<800)]
            if np.linalg.norm(early[100:500])<.06*np.linalg.norm(early):
                result=[e for e in result if not (e[1]==38 and abs(e[0]-t)<800)]
            result.append((t,pitch,float(late[b]/early[a])))
        if t+4800>len(x): continue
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


def quantize(events,step):
    if not events: return []
    tick=step/2
    phase=np.average([np.exp(2j*np.pi*t/tick) for t,_,_ in events],weights=[w for _,_,w in events])
    shift=np.angle(phase)*tick/(2*np.pi) if abs(phase)>.45 else 0.
    hits={}
    for t,p,_ in events:
        i=max(0,round((t-shift)/tick))
        hits.setdefault(i,set()).add(p)
    times=sorted(hits)
    return [dict(t=t,d=1 if t%2 or t+1 in hits else 2,p=min(hits[t]),extra=sorted(hits[t])[1:])
            for t in times]

