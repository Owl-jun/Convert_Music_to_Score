"""Paired reference trace. Stage flags are diagnostics, never inferred ground truth."""
import argparse,csv
from collections import Counter
from pathlib import Path
import numpy as np
from .bench import read,load,PARTS
from .baseline import sha,new_run,write
from .metrics import match

def trace(manifest,e1,e2):
    configs=[read(folder/'config.json') for folder in (e1,e2)]
    if any(c['manifest']!=sha(manifest) for c in configs): raise ValueError('manifest mismatch')
    root=new_run('trace',dict(manifest=sha(manifest),e1=str(e1),e2=str(e2)))
    counts=Counter()
    with (root/'trace.csv').open('x',encoding='utf8',newline='') as file:
        out=csv.writer(file)
        out.writerow('case split instrument onset pitch E1raw E1grid E2raw E2grid E1grid_delta_ms E2_target_rms stage'.split())
        for c in read(manifest)['cases']:
            if configs[0]['split'] not in ('all',c['split']): continue
            d=c['id']
            labelpath=manifest.parent/c['labels']
            if any(read(p/d/'result.json')['hashes']['labels']!=sha(labelpath) for p in (e1,e2)):
                raise ValueError('labels changed')
            labels=read(labelpath)
            for k in PARTS:
                ref=[n for n in labels if n['instrument']==k]
                preds=[[n for n in read(path/d/tag/file_name) if n['instrument']==k]
                       for path,tag in [(e1,'E1'),(e2,'E2')] for file_name in ('raw.json','quantized.json')]
                links=[match(ref,p) for p in preds]
                sr=read(e2/d/'time.json')['rate']
                target=np.load(e2/d/(k+'.npy'),mmap_mode='r')
                for i,n in enumerate(ref):
                    flags=[int(i in pairs) for pairs in links]
                    a,b,h,j=flags
                    seg=target[round(n['start']*sr):round(n['end']*sr)]
                    energy=float(np.sqrt(np.mean(seg**2)))
                    delta=min((abs(p['start']-n['start'])*1000 for p in preds[1]
                               if p['pitch']==n['pitch']),default=None)
                    if not a: stage='E1_AMT_miss'
                    elif not h: stage='E2_below_gate_rms' if energy<.0015 else 'E2_separation_or_AMT'
                    elif not j: stage='E2_grid_loss'
                    else: stage='matched_onset'
                    counts[c['split']+'/'+k+'/'+stage]+=1
                    if a and not b: counts[c['split']+'/'+k+'/E1_grid_loss']+=1
                    out.writerow([d,c['split'],k,n['start'],n['pitch'],*flags,delta,energy,stage])
    write(root/'summary.json',dict(counts))
    print(counts)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['manifest','e1','e2']: p.add_argument(name,type=Path)
    a=p.parse_args()
    trace(a.manifest,a.e1,a.e2)

