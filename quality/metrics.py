"""One-to-one reference matching on the original recording time axis."""
from collections import Counter
import numpy as np

def match(ref,pred,offset=False):
    # Maximum-cardinality bipartite matching. Greedy closest-first can lose a match.
    links={}
    edges=[]
    for r in ref:
        candidates=[]
        for j,p in enumerate(pred):
            if r.get('drum',r.get('pitch'))!=p.get('drum',p.get('pitch')): continue
            diff=abs(r['start']-p['start'])
            if diff>.0500000001: continue
            if offset and abs(r['end']-p['end'])>max(.05,.2*(r['end']-r['start']))+1e-10: continue
            candidates.append((diff,j))
        edges.append([j for _,j in sorted(candidates)])
    def augment(i,seen):
        for j in edges[i]:
            if j in seen: continue
            seen.add(j)
            if j not in links or augment(links[j],seen):
                links[j]=i
                return True
        return False
    for i in sorted(range(len(ref)),key=lambda i:len(edges[i])): augment(i,set())
    return {i:j for j,i in links.items()}

def rates(n,m,hits):
    return dict(reference=n,predicted=m,tp=hits,fp=m-hits,fn=n-hits,
                precision=hits/m if m else None,recall=hits/n if n else None,
                f1=2*hits/(n+m) if n+m else None)

def evaluate(ref,pred,parts=('guitar','piano')):
    if any(x.get('provenance')=='arrangement' for x in pred):
        raise ValueError('arrangements cannot be evaluated as detections')
    by_part={}
    remaining=[]
    missed=[]
    found=[]
    matrix=Counter()
    for part in parts:
        r=[x for x in ref if x['instrument']==part]
        p=[x for x in pred if x['instrument']==part]
        pairs=match(r,p)
        used=set(pairs.values())
        matrix[part+'->'+part]=len(pairs)
        by_part[part]={'onset':rates(len(r),len(p),len(pairs))}
        if part=='drums':
            by_part[part]['classes']={}
            for name in ('kick','snare','hat','tom','cymbal'):
                a=[x for x in r if x['drum']==name]
                b=[x for x in p if x['drum']==name]
                by_part[part]['classes'][name]=rates(len(a),len(b),len(match(a,b)))
            core=[by_part[part]['classes'][k]['f1'] for k in ('kick','snare','hat')]
            by_part[part]['coreMacro']=sum(core)/3 if None not in core else None
        else:
            by_part[part]['offset']=rates(len(r),len(p),len(match(r,p,True)))
        remaining.extend(x for j,x in enumerate(p) if j not in used)
        missed.extend(x for i,x in enumerate(r) if i not in pairs)
        found.extend(x for i,x in enumerate(r) if i in pairs)
    cross=match(missed,remaining)
    for i,x in enumerate(missed):
        dest=remaining[cross[i]]['instrument'] if i in cross else 'missing'
        matrix[x['instrument']+'->'+dest]+=1
    wrong=set(cross.values())
    for j,x in enumerate(remaining):
        if j in wrong: continue
        near=match(found,[x])
        if near:
            src=found[next(iter(near))]['instrument']
            matrix['duplicate:'+src+'->'+x['instrument']]+=1
        else: matrix['spurious->'+x['instrument']]+=1
    f=[v['onset']['f1'] for v in by_part.values()]
    return dict(parts=by_part,confusion=dict(matrix),macro=sum(f)/len(f) if f and None not in f else None)

def separation(ref,estimated,mix,other):
    if any(a.shape!=ref.shape for a in (estimated,mix,other)):
        raise ValueError('unaligned stem shapes')
    def rms(x): return float(np.sqrt(np.mean(x*x)))
    def center(x): return (x.astype(np.float64)-x.mean(axis=0)).reshape(-1)
    r,e,m,b=map(center,[ref,estimated,mix,other])
    def dot(a,c): return np.sum(a*c)
    def db(a,c): return float(10*np.log10(a/c)) if a>1e-14 and c>1e-14 else None
    def sdr(y):
        if dot(r,r)<1e-12: return None
        s=r*(dot(y,r)/dot(r,r))
        return db(dot(s,s),dot(y-s,y-s))
    score,base=sdr(e),sdr(m)
    # Project out the target first. Perfectly collinear sources are not identifiable.
    residual=b-r*(dot(b,r)/max(1e-12,dot(r,r)))
    bleed=None
    if dot(residual,residual)>max(1e-12,.0001*dot(b,b)):
        bleed=db(dot(e,residual)**2,dot(residual,residual)**2)
    return dict(si_sdr=score,mix_si_sdr=base,si_sdri=score-base if None not in (score,base) else None,
                bleed_db=bleed,rms=rms(estimated),silent=rms(ref)<1e-8)

