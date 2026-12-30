"""Run E1 first, then E2 and a paired E0 guitar control on the same cases."""
import argparse,csv,json,time
from pathlib import Path
import numpy as np
from backend import notation,guitar
from .baseline import ROOT,identity,sha,write,peak,new_run,clock,fingerprint
from .fixtures import PARTS,load,save
from .metrics import evaluate,separation
from .analysis import separate,extract,quantize

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def case_inputs(base,case):
    src={k:base/case['files'][k] for k in ('mix',*PARTS)}
    labels=base/case['labels']
    arrays={k:load(f) for k,f in src.items()}
    mix,rate=arrays['mix']
    if any(v.shape!=mix.shape or sr!=rate for v,sr in arrays.values()):
        raise ValueError('reference stereo alignment or sample rate mismatch')
    refs=read(labels)
    for r in refs:
        if r['instrument'] in PARTS and not (0<=r['start']<r['end']<=len(mix)/rate+.001 and
                type(r['pitch'])==int and 0<=r['pitch']<=127):
            raise ValueError('invalid label')
    return {k:a for k,(a,_) in arrays.items()},rate,refs,{k:sha(p) for k,p in dict(src,labels=labels).items()}

def analyze(out,tag,case,tracks,sr,refs,times):
    path=out/tag
    path.mkdir()
    instruments=PARTS[:1] if tag=='E0' else PARTS
    raw,quant,scores=[],[],{}
    unit=15/case['bpm']
    offset=case['offset']
    for k in instruments:
        events,a,x=clock(times,tag+'_'+k,extract,tracks[k],sr,k,tag=='E0')
        start=time.perf_counter()
        notes,q=quantize(events,case['bpm'],offset)
        if tag=='E0':
            original=guitar.transcribe(a,x,case['bpm'],offset)
            if notes!=[{f:n[f] for f in ('t','d','p','extra')} for n in original]:
                raise ValueError('E0 event mismatch')
        times[tag+'_grid_'+k]=time.perf_counter()-start
        raw.extend(events)
        quant.extend(q)
        score=dict(mode=k,bpm=case['bpm'],meter=case['meter'],offset=offset,
                   length=max(1,round((len(tracks[k])/sr-offset)/unit)),
                   parts=[dict(name=k,visible=True,notes=notes)])
        scores[k]=score
        (path/(k+'.musicxml')).write_text(clock(times,tag+'_xml_'+k,notation.musicxml,score),encoding='utf8')
    write(path/'raw.json',raw)
    write(path/'score.json',scores)
    write(path/'quantized.json',quant)
    ambiguous=[]
    for n in raw:
        if n['instrument']=='guitar' and any(p['instrument']=='piano' and p['pitch']==n['pitch']
                and abs(p['start']-n['start'])<=.05 for p in raw):
            ambiguous.append(dict(start=n['start'],pitch=n['pitch'],candidates=list(PARTS),
                                  reason='unison or bleed; both retained',review_required=True))
    write(path/'review.json',ambiguous)
    return dict(raw=evaluate(refs,raw,instruments),quantized=evaluate(refs,quant,instruments),
                ambiguous=len(ambiguous),piano='NOT RUN' if tag=='E0' else 'experimental')

def run(manifest,experiment,split):
    cases=read(manifest)['cases']
    cases=[c for c in cases if split=='all' or c['split']==split]
    if not cases: raise ValueError('empty split')
    config=dict(identity(),experiment=experiment,manifest=sha(manifest),split=split,
        separator='htdemucs_6s 5c90dfd2, 44100 stereo, 1s overlap',amt='Basic Pitch 0.4.0 ONNX CPU',
        thresholds=dict(onset=.53,peak=.48,frame=.35,min_frames=5,guitar=[40,88],piano=[21,108]),
        input='stereo PCM16; native stereo -> mono 22050 for AMT; E0 via mono PCM16 16000',
        cache='no cross-run cache; E0 and E2 share separator pass; weights reused in process')
    root=new_run(experiment,config)
    with (root/'metrics.csv').open('x',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow('case split experiment domain instrument criterion reference predicted tp fp fn precision recall f1'.split())
        for c in cases:
            name=c['id']
            if not name or not name.replace('_','').replace('-','').isalnum(): raise ValueError('invalid case id')
            print(name,flush=True)
            out=root/name
            out.mkdir()
            start=time.perf_counter()
            audio,sr,refs,hashes=case_inputs(manifest.parent,c)
            times={}
            mix=audio['mix']
            unit=60/c['bpm']
            beats=np.arange(c['offset'],len(mix)/sr,unit).tolist()
            write(out/'time.json',dict(rate=sr,channels=2,duration=len(mix)/sr,source='manifest fixed grid, not detected',
                                        bpm=c['bpm'],meter=c['meter'],beats=beats,downbeats=beats[::c['meter']]))
            record=dict(id=name,split=c['split'],kind=c['kind'],hashes=hashes,cacheKey=fingerprint([config,c,hashes]),
                        times=times,experiments={},separation={},vram=None,quality='BLOCKED' if c['kind']=='synthetic' else 'UNREVIEWED')
            if experiment=='E1':
                tracks=audio
            else:
                tracks=clock(times,'htdemucs_6s',separate,mix,sr)
                for k,other in [('guitar','piano'),('piano','guitar')]:
                    save(out/(k+'.wav'),tracks[k],sr)
                    np.save(out/(k+'.npy'),tracks[k],allow_pickle=False)
                    record['separation'][k]=separation(audio[k],tracks[k],mix,audio[other])
            for tag in (['E1'] if experiment=='E1' else ['E0','E2']):
                result=analyze(out,tag,c,tracks,sr,refs,times)
                record['experiments'][tag]=result
                for domain in ['raw','quantized']:
                    for k,criteria in result[domain]['parts'].items():
                        for criterion,stats in criteria.items():
                            writer.writerow([name,c['split'],tag,domain,k,criterion,*stats.values()])
            record.update(peakProcessBytes=peak(),elapsed=time.perf_counter()-start)
            write(out/'result.json',record)
            f.flush()
    print(root,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('experiment',choices=['E1','E2'])
    p.add_argument('--manifest',type=Path,default=ROOT/'signals/manifest.json')
    p.add_argument('--split',choices=['dev','held-out','all'],default='all')
    args=p.parse_args()
    run(args.manifest,args.experiment,args.split)

