"""Score only explicitly annotated instruments, without changing existing runs."""
import argparse,json,math
from pathlib import Path
from .metrics import evaluate
from .baseline import write

def checked(path,parts):
    events=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(events,list): raise ValueError('expected event array')
    for n in events:
        if n['instrument'] not in parts: continue
        if not math.isfinite(n['start']) or n['start']<0: raise ValueError('startSeconds')
        if n['instrument']=='drums':
            if n['drum'] not in ('kick','snare','hat','tom','cymbal','unknown'): raise ValueError('drum class')
        elif type(n['pitch'])!=int or not 0<=n['pitch']<=127 or not math.isfinite(n['end']) or n['end']<=n['start']:
            raise ValueError('invalid note')
    return events

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('reference',type=Path)
    p.add_argument('prediction',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--parts',nargs='+',required=True,choices=['piano','guitar','bass','vocals','drums'])
    args=p.parse_args()
    write(args.output,evaluate(checked(args.reference,args.parts),checked(args.prediction,args.parts),args.parts))

