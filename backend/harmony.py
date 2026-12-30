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

def supported(w,key,v,b,target):
    """Keep harmonic function separate from observed pitch content."""
    base=classify(w,key,v,b,target)
    names=list(SHARP if key and key['fifths']>0 else ROOTS)
    if key and key['fifths']==-6: names[11]='Cb'
    bass=int(b.argmax()) if b.max()>=.7 else None
    strong=set(np.flatnonzero(w>=max(.10,.40*w.max())))
    options=[]
    for root in strong:
        for suffix,intervals in [('sus2',(2,7)),('sus4',(5,7)),('add9',(2,4,7)),
                                 ('7',(4,7,10)),('maj7',(4,7,11)),('m7',(3,7,10)),
                                 ('9',(2,4,7,10)),('maj9',(2,4,7,11)),('m9',(2,3,7,10))]:
            pcs={root}|{(root+i)%12 for i in intervals}
            if pcs!=strong or sum(w[list(pcs)])<.81: continue
            if suffix.startswith('sus') and max(w[(root+3)%12],w[(root+4)%12])>.05: continue
            options.append((root,names[root]+suffix))
    preferred=[item for item in options if item[0]==bass]
    if len(preferred or options)==1:
        root,symbol=(preferred or options)[0]
        if symbol!=base['label']:
            base=dict(label=symbol,kind='observed',function='')
    label=base['label']
    if label=='?': return base
    name=label[:2] if label[1:2] in ('#','b') else label[0]
    # Borrowed symbols can use the parallel key's accidental spelling.
    root=11 if name=='Cb' else (SHARP if '#' in name else ROOTS).index(name)
    suffix=label[len(name):]
    third=3 if suffix.startswith(('m7','m9','dim')) or suffix=='m' else 4
    third={'sus2':2,'sus4':5}.get(suffix,third)
    pcs={root,(root+third)%12,(root+(6 if suffix=='dim' else 7))%12}
    if suffix.endswith(('7','9')) and suffix!='add9':
        pcs.add((root+(11 if 'maj' in suffix else 10))%12)
    if suffix.endswith('9'): pcs.add((root+2)%12)
    coverage=float(w[list(pcs)].sum())
    if len(pcs)>3 and (not pcs<=strong or coverage<.81):
        simple=triad(w,key,v,b)
        if simple=='?': return dict(label='?',kind='unknown',function='')
        return dict(label=simple,kind='observed',function='',review_required=True)
    if bass in pcs and bass!=root and bass in strong:
        base['label']+='/'+names[bass]
    return dict(base,coverage=coverage,review_required=True)


def progression(regions,key,melody,bass):
    observations=[(w,histogram(melody,t,t+span),histogram(bass,t,t+span)) for t,span,w in regions]
    roots=[triad(w,key,v,b) for w,v,b in observations]
    result=[]
    for i,(w,v,b) in enumerate(observations):
        target=roots[i+1] if i+1<len(roots) else None
        if i+2<len(roots) and np.dot(w,observations[i+1][0])>.93*np.linalg.norm(w)*np.linalg.norm(observations[i+1][0]):
            target=roots[i+2]
        chord=supported(w,key,v,b,target)
        result.append(dict(t=regions[i][0],**chord))
    return result

