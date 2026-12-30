"""Read-only first 30s comparison. PDF counts are pages, not hit labels."""
from collections import Counter
from pathlib import Path
from backend import audio, drumtrack, notation
import pymupdf
import xml.etree.ElementTree as ET

for mic in (5,9,10,6,7,8,13):
    x=audio.decode(next(Path('valid_source').glob(f'*{mic:04d}*wav')))[:480000]
    raw=drumtrack.raw_hits(x)
    notes=drumtrack.quantize(raw,480000/155)
    s=dict(mode='drums',meter=4,bpm=155,parts=[dict(name='Kit',visible=True,notes=notes)])
    grid=Counter(p for n in notes for p in [n['p']]+n['extra'])
    xml=ET.fromstring(notation.musicxml(s))
    with pymupdf.open(stream=notation.render(s,str(mic)),filetype='pdf') as pdf:
        print(mic,dict(Counter(p for _,p,_ in raw)),dict(grid),len(xml.findall('.//unpitched')),len(pdf),flush=True)
        assert sum(grid.values())==len(xml.findall('.//unpitched'))

