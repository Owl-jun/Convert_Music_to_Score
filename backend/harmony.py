"""Context-aware chord hypotheses. Every chromatic tone needs acoustic support."""
import numpy as np
from .tonality import ROOTS,SHARP,diatonic,make_key,triad,histogram

def degree_names(key):
    return ('i ii° III iv v VI VII' if 'minor' in key['name'] else 'I ii iii IV V vi vii°').split()

def classify(weights,key,voice,low,target=None):
    basic=triad(weights,key,voice,low)
    default=dict(label=basic,kind='diatonic' if key and basic!='?' else 'unknown',function='')
    if not key or not weights.max(): return default
    chords=list(diatonic(key))
    names=degree_names(key)
    tonic=key['scale'][0]
    parallel=make_key(tonic,int('major' in key['name']))
    candidates=[]
    def consider(pcs,label,kind,function,bonus):
        tones=weights[pcs]
        if tones.min()<weights.max()*.12 or tones.sum()<.39: return
        chromatic=[p for p in pcs if p not in key['scale']]
        if chromatic and min(weights[chromatic])<max(.052,weights.max()*.24): return
        score=tones.sum()+.14*low[pcs[0]]+.13*voice[pcs].sum()+bonus
        candidates.append((float(score),label,kind,function))
    for i,(pcs,label) in enumerate(chords):
        consider(pcs,label,'diatonic',names[i],.06)
        seventh=key['scale'][(i+6)%7]
        if weights[seventh]>.11 and weights[seventh]>.4*weights[pcs].max() and 'dim' not in label:
            suffix='maj7' if (seventh-pcs[0])%12==11 else '7'
            consider(pcs+[seventh],label+suffix,'diatonic',names[i]+'7',-.045)
    for i,(pcs,label) in enumerate(diatonic(parallel)):
        if all(p in key['scale'] for p in pcs): continue
        consider(pcs,label,'modal',parallel['name']+' · '+degree_names(parallel)[i],-.055)
    # Only label applied dominants when the next distinct harmony resolves.
    if target is not None:
        for i,(pcs,label) in enumerate(chords):
            if target!=label or 'dim' in label: continue
            for interval,kind,fn in [(7,'secondary','V7'),(1,'substitute','SubV7')]:
                root=(pcs[0]+interval)%12
                if i==0 and interval==7: kind='dominant'
                tones=[root,(root+4)%12,(root+7)%12,(root+10)%12]
                if weights[tones[3]]<.08 or weights[root]<.10: continue
                symbol=(ROOTS if interval==1 or key['fifths']<=0 else SHARP)[root]+'7'
                consider(tones,symbol,kind,fn+'/'+names[i]+' → '+label,.035)
    if not candidates: return default
    candidates.sort(reverse=True)
    best,label,kind,function=candidates[0]
    if best<.6: return default
    rival=next((r for r in candidates if r[1]!=label),None)
    if rival and best-rival[0]<.035: return default
    return dict(label=label,kind=kind,function=function)

def progression(regions,key,melody,bass):
    observations=[(w,histogram(melody,t,t+span),histogram(bass,t,t+span)) for t,span,w in regions]
    roots=[triad(w,key,v,b) for w,v,b in observations]
    result=[]
    for i,(w,v,b) in enumerate(observations):
        target=roots[i+1] if i+1<len(roots) else None
        if i+2<len(roots) and np.dot(w,observations[i+1][0])>.93*np.linalg.norm(w)*np.linalg.norm(observations[i+1][0]):
            target=roots[i+2]
        chord=classify(w,key,v,b,target)
        result.append(dict(t=regions[i][0],**chord))
    return result

