"""Change one input property at a time, keeping the E4 decoder fixed."""
import sys
from pathlib import Path
from collections import Counter
import torch
from revision3.direct import runtime, direct
from quality.baseline import write
from quality.fixtures import RATE, save
from .live import load
from .check import trace, read


def probe(src,dest):
    torch.set_num_threads(4)
    ctx = runtime()
    predict = direct(ctx)
    dest.mkdir(parents=True,exist_ok=False)
    def side(name):
        path, = src.glob('* - 마샬 '+name+'.wav')
        return load(path)[:30*RATE]
    left,right = side('L'),side('R')
    for key,x in [('L',left),('R',right),('sum8x',(left+right)*8)]:
        folder = dest/key
        folder.mkdir()
        if abs(x).max()>1:
            raise ValueError('clipping')
        save(folder/'input.wav',x)
        notes = predict(x,RATE,folder)
        write(folder/'raw.json',notes)
        events = trace(read(folder/'tokens.json'),ctx[2])
        result = dict(programs=dict(Counter(e['value'] for e in events if e['type']=='program')),
                      notes=dict(Counter(n['program'] for n in notes)))
        write(folder/'result.json',result)
        print(key,result,flush=True)


if __name__=='__main__':
    probe(*map(Path,sys.argv[1:]))
