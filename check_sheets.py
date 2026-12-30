"""Print one page per mode from an isolated triad and test impulses."""
from pathlib import Path
import numpy as np
import pymupdf
from backend import sheets,notation,audio

out=Path('data/check')
out.mkdir(parents=True,exist_ok=True)
t=np.arange(16000)/16000
x=sum(.12*np.sin(2*np.pi*f*t) for f in [130.81,164.81,196,523.25])
x[:600]+=np.random.default_rng(5).normal(size=600)*.09
audio.save(out/'triad.wav',np.tile(x,8))
for mode,s in sheets.build(out/'triad.wav',120,4).items():
    data=notation.render(s,mode.title()+' | Triad test')
    (out/(mode+'.pdf')).write_bytes(data)
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        assert len(doc)==1
        doc[0].get_pixmap(clip=pymupdf.Rect(0,0,595,220)).save(out/(mode+'.png'))
        print(mode,len(data))
