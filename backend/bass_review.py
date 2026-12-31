"""Optional release and reattack review for unedited performance events."""
import numpy as np
from .audio import RATE


def reattack(x, center, unit):
    """Require simultaneous low body and upper partial growth at a beat."""
    i=round(center*RATE)
    if i<1280 or i+1280>len(x): return False
    frames=np.lib.stride_tricks.sliding_window_view(x[i-1280:i+1280],640)[::80]
    mag=abs(np.fft.rfft(frames*np.hanning(640)))
    body=np.linalg.norm(mag[:,1:11],axis=1)
    upper=np.linalg.norm(mag[:,11:39],axis=1)
    reach=min(5,round(unit*.22/.005))
    for k in range(12-reach,13+reach):
        if (body[k]>.15 and body[k]>1.32*body[k-6] and
                upper[k]>max(.045*body[k],1.55*upper[k-6]) and
                np.median(body[k:k+5])>.78*body[k]):
            return True
    return False


def suggest(x,raw,score):
    from .bass import project
    bpm=score['bpm']
    alignment=score.get('bassAlignment',{})
    if alignment.get('bpm',bpm)!=bpm: return []
    offset=score.get('offset',0)
    shift=alignment.get('shift',0.)
    origin=offset+shift
    unit=15/bpm
    baseline={n['rawIndex']:n for n in project(raw,bpm,offset,shift)}
    notes=score['parts'][0]['notes']
    ordered=sorted(enumerate(notes),key=lambda pair:pair[1]['t'])
    changes=[]
    def original(n):
        i=n.get('rawIndex')
        return (type(i)==int and i in baseline and not n.get('extra') and not n.get('collisions')
                and all(n[key]==baseline[i][key] for key in ('t','d','p')))
    for pos,(index,n) in enumerate(ordered):
        if not original(n): continue
        t=n['t']
        end=t+n['d']
        source=raw[n['rawIndex']]
        # Only inspect beats inside a stable note, never
        # invent an attack from duration, bar position, or a drum hit alone.
        cuts=[]
        for tick in range(t+1,end):
            at=origin+tick*unit
            if tick%4 or min(at-source['start'],source['end']-at)<.095:
                continue
            if reattack(x,at,unit): cuts.append(tick)
        if cuts:
            changes.append(dict(index=index,kind='split',cuts=cuts,time=origin+cuts[0]*unit))
            continue
        if pos+1==len(ordered): continue
        nxt=ordered[pos+1][1]
        if nxt['t']!=end+1 or not original(nxt): continue
        gap=raw[nxt['rawIndex']]['start']-source['end']
        edge=origin+end*unit
        residual=(source['end']-edge)/unit
        if (0<=gap<min(.055,.38*unit) and residual>.3 and end%4!=0
                and (n['d']+1 in (2,3,4,6,8) or nxt['t']%4==0)
                and source['periodicity']>.85):
            changes.append(dict(index=index,kind='join',duration=n['d']+1,time=edge))
        elif (t%4==3 and n['d']==2 and residual<-.32 and gap>unit and
              edge>1.5*unit and edge<len(x)/RATE):
            # A muted pickup with a silent tail can end on the beat,
            # leaving one eighth rest instead of a tie and a sixteenth rest.
            a,b,c=[round((edge-u*unit)*RATE) for u in (1.4,.5,.07)]
            body=float(np.std(x[a:b]))
            if body>.002 and np.std(x[b:c])<.15*body:
                changes.append(dict(index=index,kind='mute',duration=1,time=edge-unit))
    return changes
