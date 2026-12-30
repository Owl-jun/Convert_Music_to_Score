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
    return events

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

