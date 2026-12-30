"""Offline candidates only. No arrangement or reference labels are used."""
from pathlib import Path
import sys
import csv
import numpy as np
from quality.analysis import separate, extract
from quality.baseline import write, sha
from quality.metrics import separation
from revision31.live import load
from revision3.direct import direct
from backend.timing import project, TempoMap


def compare(dest):
    dest.mkdir(parents=True,exist_ok=False)
    inputs={}
    for stage,pattern in [('piano','*YC88.wav'),('band','*Stereo Out.wav')]:
        path,=Path('valid_source').glob(pattern)
        x=load(path)[:44100*30]
        if len(x)!=1323000 or not np.array_equal(x,load(Path('data/live')/(stage+'.wav'))):
            raise ValueError('unaligned '+stage)
        inputs[stage]=x
    predict=direct()
    for stage,x in inputs.items():
        folder=dest/stage
        folder.mkdir()
        stem=x if stage=='piano' else separate(x,44100)['piano']
        basic=extract(stem,44100,'piano')[0]
        mt=[n for n in predict(x,44100,folder) if n['instrument']=='piano']
        result=dict(inputSha256=sha(Path('data/live')/(stage+'.wav')),counts=[len(basic),len(mt)])
        if stage=='band':
            result.update(separation(inputs['piano'],stem,x,load(Path('data/live/guitar.wav'))))
        # One-to-one agreement is a review aid, never an accuracy estimate.
        pairs=sorted((abs(a['start']-b['start']),i,j) for i,a in enumerate(basic)
                     for j,b in enumerate(mt) if a['pitch']==b['pitch'] and abs(a['start']-b['start'])<=.05)
        matched=[set(),set()]
        for _,i,j in pairs:
            if i not in matched[0] and j not in matched[1]:
                matched[0].add(i)
                matched[1].add(j)
        result['agreement']=len(matched[0])
        for name,notes,supported in zip(('basic','ymt'),(basic,mt),matched):
            for i,n in enumerate(notes):
                n.update(review_required=True,confidence=None,
                         evidence='both' if i in supported else 'single')
            write(folder/(name+'-raw.json'),notes)
            write(folder/(name+'-grid.json'),project(notes,TempoMap([(0,155)])))
        with (folder/'review.csv').open('x',newline='',encoding='utf-8-sig') as f:
            rows=csv.writer(f)
            rows.writerow(['start_s','end_s','MIDI','engine','agreement','confidence','onset_plus_energy'])
            for n in sorted(basic+mt,key=lambda e:e['start']):
                rows.writerow([n['start'],n['end'],n['pitch'],n['provenance'],n['evidence'],
                               'uncalibrated',n.get('strength','')])
        write(folder/'summary.json',result)
        print(stage,result,flush=True)


def independent(path,dest,bpm):
    # Only explicitly selected, isolated stereo PCM16 recordings.
    if not 30<=bpm<=240: raise ValueError('BPM must be 30–240')
    source=load(path)
    dest.mkdir(parents=True,exist_ok=False)
    import torch
    torch.set_num_threads(4)
    notes=extract(source,44100,'piano')[0]
    for n in notes:
        n.update(review_required=True,confidence=None,evidence='isolated input, experimental')
    write(dest/'raw.json',notes)
    write(dest/'grid.json',project(notes,TempoMap([(0,bpm)])))
    write(dest/'source.json',dict(sha256=sha(path),bpm=bpm,frames=len(source),
                                  workflow='experimental independent keyboard',count=len(notes)))
    print('Experimental keyboard candidates',len(notes))


if __name__=='__main__':
    if sys.argv[1]=='--isolated':
        independent(Path(sys.argv[2]),Path(sys.argv[3]),int(sys.argv[4]))
    else:
        compare(Path(sys.argv[1]))
