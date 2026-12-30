"""Join paired experiment outputs, refusing mismatched cases and mixes."""
import argparse,csv
from collections import Counter
from pathlib import Path
from .bench import read,write
from .baseline import new_run,sha
from .metrics import rates

def collect(folder):
    return {p.parent.name:read(p) for p in folder.glob('*/result.json')}

def report(one,two):
    a,b=collect(one),collect(two)
    if not a or set(a)!=set(b): raise ValueError('incomplete or unmatched cases')
    c1,c2=[read(folder/'config.json') for folder in (one,two)]
    for key in ['manifest','split','amt','thresholds','versions','weights']:
        if c1[key]!=c2[key]: raise ValueError('mismatch: '+key)
    by_split={}
    for name in a:
        if a[name]['hashes']!=b[name]['hashes']: raise ValueError(name)
        split=a[name]['kind']+'-'+a[name]['split']
        by_split.setdefault(split,[]).append(name)
    root=new_run('comparison',dict(E1=str(one),E2=str(two),manifest=c1['manifest']))
    summary={}
    with (root/'comparison.csv').open('x',encoding='utf8',newline='') as csvfile:
        w=csv.writer(csvfile)
        w.writerow('split experiment domain criterion instrument reference predicted tp fp fn precision recall f1'.split())
        for split,names in by_split.items():
            for tag,data in [('E0',b),('E1',a),('E2',b)]:
                for domain in ['raw','quantized']:
                    obs=[data[n]['experiments'][tag][domain] for n in names]
                    counts=Counter()
                    for o in obs: counts.update(o['confusion'])
                    for crit in ('onset','offset'):
                        parts={}
                        for k in obs[0]['parts']:
                            rows=[o['parts'][k][crit] for o in obs]
                            totals=rates(*(sum(r[f] for r in rows) for f in ['reference','predicted','tp']))
                            parts[k]=totals
                            w.writerow([split,tag,domain,crit,k,*totals.values()])
                        f=[v['f1'] for v in parts.values()]
                        macro=sum(f)/2 if len(f)==2 and None not in f else None
                        key='/'.join([split,tag,domain,crit])
                        summary[key]=dict(parts=parts,macro=macro)
                        if crit=='onset': summary[key]['confusion']=dict(counts)
                        print(key,*[round(x,3) if x is not None else '-' for x in f+[macro]])
    write(root/'summary.json',summary)
    with (root/'separation.csv').open('x',encoding='utf8',newline='') as fp:
        w=csv.writer(fp)
        w.writerow('case split part si_sdr mix_si_sdr si_sdri bleed_db rms silent false_notes_if_silent'.split())
        for name,case in b.items():
            for k,v in case['separation'].items():
                fp_count=case['experiments']['E2']['raw']['parts'][k]['onset']['fp'] if v['silent'] else None
                w.writerow([name,case['split'],k,*(v[f] for f in 'si_sdr mix_si_sdr si_sdri bleed_db rms silent'.split()),fp_count])
    print(root)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('e1',type=Path)
    p.add_argument('e2',type=Path)
    args=p.parse_args()
    report(args.e1,args.e2)

