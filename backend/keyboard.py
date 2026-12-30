"""Explicit keyboard experiments. Preserve each model's output before projecting."""
from collections import defaultdict
import json


def agreement(basic, direct):
    by_pitch=defaultdict(list)
    for j,n in enumerate(direct):
        by_pitch[n['pitch']].append((n['start'],j))
    pairs=sorted((abs(n['start']-start),i,j) for i,n in enumerate(basic)
                 for start,j in by_pitch[n['pitch']] if abs(n['start']-start)<=.050000001)
    used=[{},{}]
    for _,i,j in pairs:
        if i not in used[0] and j not in used[1]:
            used[0][i]=j
            used[1][j]=i
    for notes,links in zip((basic,direct),used):
        for i,n in enumerate(notes):
            n.update(peer=links.get(i),evidence='both' if i in links else 'single',
                     review_required=True,confidence=None)
    return len(used[0])


def score(notes,mode,bpm,source):
    unit=15/bpm
    groups=defaultdict(list)
    for i,n in enumerate(notes):
        if 21<=n['pitch']<=108:
            groups[round(n['start']/unit)].append(i)
    events=[]
    for t,indices in sorted(groups.items()):
        if events:
            prev=events[-1]
            prev['d']=min(prev['d'],t-prev['t'])
        pitches=sorted({notes[i]['pitch'] for i in indices})
        end=max(round(notes[i]['end']/unit) for i in indices)
        events.append(dict(t=t,d=max(1,end-t),p=pitches[0],extra=pitches[1:],
                           rawIndices=indices,matched=sum(notes[i]['peer'] is not None for i in indices)))
    return dict(mode=mode,bpm=bpm,meter=4,offset=0,source=source,review_required=True,
                parts=[dict(name='Basic Pitch' if mode=='keysBP' else 'YourMT3+',visible=True,notes=events)])


def run(folder,source,bpm):
    import torch
    from revision31.live import load
    from revision3.direct import direct
    from quality.analysis import extract,separate
    from quality.baseline import sha
    torch.set_num_threads(4)
    x=load(folder/'input')
    stem=x if source=='stem' else separate(x,44100)['piano']
    basic=extract(stem,44100,'piano')[0]
    mt=[n for n in direct()(x,44100,folder) if n['instrument']=='piano']
    count=agreement(basic,mt)
    info=dict(source=source,sha256=sha(folder/'input'),frames=len(x),sampleRate=44100,
              basicInput='HTDemucs 6s piano' if source=='mix' else 'independent stem',
              directInput=source,matched=count,basic=len(basic),direct=len(mt),gridBpm=bpm)
    engines=dict(keysBP=basic,keysMT=mt)
    with (folder/'keyboard.json').open('x',encoding='utf8') as f:
        json.dump(dict(info=info,events=engines),f,allow_nan=False)
    return info,{mode:score(notes,mode,bpm,source) for mode,notes in engines.items()}
