"""Monophonic, sounding MIDI. Detection never sees a tempo or a score."""
import numpy as np
from .audio import RATE

ENGINE='bass-periodicity-v1'
HOP=RATE//100


def features(x):
    # Low-pass by averaging before decimation. Compare overlapping waveforms
    # at each lag with energy normalization, including the low B period.
    y=np.pad(x,(0,-len(x)%4)).reshape(-1,4).mean(1)
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(y,200),400)[::40]
    pitch=[]
    strength=[]
    spectrum=[]
    for i in range(0,len(frames),512):
        f=frames[i:i+512].astype(float)
        f-=f.mean(axis=1,keepdims=True)
        power=np.cumsum(f*f,axis=1)
        corr=np.fft.irfft(abs(np.fft.rfft(f,1024))**2,1024)[:,:137]
        energy=power[:,-1:]+power[:,::-1][:,:137]-np.pad(power[:,:136],((0,0),(1,0)))
        r=2*corr/np.maximum(energy,1e-12)
        peaks=(r[:,1:-1]>r[:,:-2])&(r[:,1:-1]>=r[:,2:])
        maxima=np.where(peaks,r[:,1:-1],0)
        # Prefer the shortest well-supported period. Resolve strong second
        # harmonics when the longer period explains substantially more energy.
        lag=1+np.argmax(maxima>=np.maximum(.65,.92*maxima.max(1,keepdims=True)),axis=1)
        row=np.arange(len(f))
        a,b,c=(r[row,lag+k] for k in (-1,0,1))
        delta=np.clip(.5*(c-a)/np.maximum(2*b-a-c,1e-9),-.5,.5)
        midi=np.rint(69+12*np.log2(4000/(lag+delta)/440))
        pitch.extend(np.where((lag>1)&(midi>=23)&(midi<=67),midi,0).astype(int))
        strength.extend(b)
        spectrum.extend(abs(np.fft.rfft(f[:,80:320]*np.hanning(240),256)))
    return np.array(pitch),np.array(strength),np.array(spectrum)


def detect(x):
    if len(x)<HOP*6 or np.max(np.abs(x))<1e-4: return []
    pitch,periodicity,spec=features(x)
    level=np.linalg.norm(spec[:,1:27],axis=1)
    ref=np.percentile(level,95)
    gate=max(.008,ref*.055,level.max()*.012)
    pitch[level<gate]=0
    # A note needs a stable periodic body. Short glitches cannot split a hold.
    smooth=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(pitch,2),5),axis=1).astype(int)
    boundaries=np.r_[0,np.flatnonzero(np.diff(smooth))+1,len(smooth)]
    runs=[]
    for a,b in zip(boundaries,boundaries[1:]):
        p=int(smooth[a])
        if not p or b-a<7: continue
        if runs and runs[-1][2]==p and a-runs[-1][1]<=6:
            runs[-1][1]=int(b)
        else:
            runs.append([int(a),int(b),p])

    # Relative increase of bass energy and independent upper-partial attacks.
    # High-frequency transients alone never create a note in an unvoiced gap.
    upper=np.linalg.norm(spec[:,14:95],axis=1)
    def prior(z): return np.pad(z,(4,0))[:-4]
    rise=(level-prior(level))/np.maximum(level,gate)
    snap=(upper-prior(upper))/np.maximum(upper,gate*.2)
    # A bright spill over a held bass can produce a strong snap. Require
    # a concurrent envelope change in the bass band for that cue.
    window=np.lib.stride_tricks.sliding_window_view(np.pad(level,(6,2)),9)
    change=np.ptp(window,axis=1)/np.maximum(gate,window.max(axis=1))
    # Ignore the bright edge of a mute when bass energy falls away.
    ringing=window[:,-1]>.55*window.max(axis=1)
    novelty=np.maximum(rise,np.where((upper>.025*level)&(change>.10)&ringing,snap*.58,0))
    peaks=np.lib.stride_tricks.sliding_window_view(np.pad(novelty,4),9).max(1)
    attacks=np.flatnonzero((novelty==peaks)&(novelty>.31)&(level>gate))
    notes=[]
    last_end=0
    for a,b,p in runs:
        # A pluck can precede stable periodicity, especially on low strings.
        # Do not attribute the preceding note's attack to the next note.
        near=attacks[(attacks>=max(last_end,a-10))&(attacks<=a+4)]
        start=int(near[np.argmax(novelty[near])]) if len(near) else a
        onset='attack' if len(near) else 'periodic'
        if (not len(near) and notes and 0<a-last_end<=10 and
                np.all(smooth[last_end:a]) and notes[-1]['pitch']!=p):
            # A continuously voiced slide starts when the old pitch departs.
            start=last_end
            onset='transition'
        last_end=b
        cuts=[start]
        for j in attacks[(attacks>=start+8)&(attacks<=b-6)]:
            if j-cuts[-1]>=8 and j>a: cuts.append(int(j))
        for i,(left,right) in enumerate(zip(cuts,cuts[1:]+[b])):
            # A rise peaks after the pluck. Locate its steepest edge within
            # the same 40 ms comparison window, without shifting held notes.
            at=left
            if (i or len(near)) and left>=4:
                curve=level if rise[left]>=.31 else upper
                stop=left+3 if rise[left]>.85 else left+1
                at=left-3+int(np.argmax(np.diff(curve[left-4:stop])))
            # Never let two adjacent periodic runs reuse the same edge.
            if notes and notes[-1]['sample']>=at*HOP: at=max(a,left)
            t=int(at*HOP)
            if notes: notes[-1]['end']=min(notes[-1]['end'],t/RATE)
            notes.append(dict(sample=t,start=t/RATE,end=int(min(right*HOP,len(x)))/RATE,pitch=p,
                              evidence='attack' if i else onset,
                              periodicity=float(np.median(periodicity[max(a,left):right])),
                              provenance=ENGINE,review_required=True))
    return notes


def project(raw,bpm,offset=0,shift=0.):
    unit=15/bpm
    notes=[]
    for i,n in enumerate(raw):
        if n['end']<=offset: continue
        t=max(0,round((n['start']-offset-shift)/unit))
        end=round((n['end']-offset-shift)/unit)
        if notes:
            prev=notes[-1]
            if prev['t']==t:
                prev.setdefault('collisions',[]).append(i)
                continue
            prev['d']=min(t-prev['t'],prev['d'])
        notes.append(dict(t=t,d=max(1,end-t),p=n['pitch'],rawIndex=i))
    return notes


def aligned_project(raw,bpm,offset,attacks):
    """Use the drum grid only if it stays stable and also fits bass onsets."""
    from .drumtrack import grid_shift
    unit=15/bpm
    original=project(raw,bpm,offset)
    starts=np.array([n['start']-offset for n in raw if n['start']>=offset])
    pulses=np.sort([t/RATE for t,p,_ in attacks if p in (36,38)])
    info=dict(shift=0.,reason='sparse',bpm=bpm)
    if len(starts)<12 or len(pulses)<24 or np.ptp(pulses)<unit*32:
        return original,info
    shift=grid_shift(attacks,unit*RATE)/RATE
    # Test the proposed phase in each quarter independently. A drifting
    # tempo or conflicting sections must not trigger a global correction.
    phases=np.exp(2j*np.pi*(pulses-shift)/unit)
    regions=[np.mean(section) for section in np.array_split(phases,4)]
    if any(abs(z)<.65 or abs(np.angle(z))>2*np.pi*.14 for z in regions):
        return original,dict(info,reason='unstable')
    def error(seconds):
        delta=starts-seconds
        return np.abs(delta-np.rint(delta/unit)*unit)
    before,after=error(0),error(shift)
    # A phase near the wrap boundary can fit the neighbouring subdivision
    # almost as well. Do not move the majority of already placed attacks.
    retained=np.mean(np.rint(starts/unit)==np.rint((starts-shift)/unit))
    if (abs(shift)<.08*unit or abs(shift)>.47*unit or
        retained<.55 or after.mean()>.8*before.mean() or np.mean(after<before)<.65):
        return original,dict(info,reason='weak')
    updated=project(raw,bpm,offset,shift)
    if len(updated)<len(original):
        return original,dict(info,reason='collision')
    return updated,dict(info,reason='aligned',shift=shift,
                        medianBeforeMs=round(float(np.median(before))*1000,1),
                        medianAfterMs=round(float(np.median(after))*1000,1))
