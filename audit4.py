"""Read-only revision 4 checks, from repository root."""
from pathlib import Path
import sys
import numpy as np
from backend import audio, drumtrack, notation, sheets
from revision31.live import load

def report(name,x,bpm,native=None):
    raw=drumtrack.raw_hits(x)
    if native is not None:
        evidence=drumtrack.high_attacks(native,44100)
        print("native",len(evidence))
        raw=drumtrack.supplement(raw,evidence,44100)
    notes=drumtrack.quantize(raw,480000/bpm)
    s=dict(mode='drums',parts=[dict(name='Kit',visible=True,notes=notes)],meter=4,bpm=bpm)
    hats=[t for t,p,w in raw if p==42]
    both=sum(38 in [n['p']]+n['extra'] and 42 in n['extra'] for n in notes)
    svg=notation.render(s,'Kit',True)
    print(name,len(x)/16000,bpm,len(hats),sum(42 in [n['p']]+n['extra'] for n in notes),
          notation.musicxml(s).count('<notehead>x'),svg.count('#E0A9'),both)
    return hats

if __name__=='__main__':
    for pattern in ('*0008*wav','*Stereo Out.wav'):
        path=next(Path('valid_source').glob(pattern))
        report(pattern,audio.decode(path)[:480000],155)
        report(pattern,audio.decode(path)[:480000],155,load(path)[:1323000].mean(1))
    from backend import stems,tempo
    from collections import Counter
    folder=Path(sys.argv[1])
    mix=audio.decode(Path('data/live/band.wav'))
    print('tempo',tempo.estimate(mix))
    for p in Path('data/projects').glob('*/drums.wav'):
        cached=stems.read_wave(p.parent/'mix.wav')
        if len(cached)>=len(mix) and np.corrcoef(cached[:len(mix)],mix)[0,1]>.999:
            report('cached',stems.read_wave(p)[:len(mix)],155)
    if not folder.exists():
        folder.mkdir()
        with (folder/'input').open('xb') as f:
            f.write(Path('data/live/band.wav').read_bytes())
        stems.separate(folder,lambda *args:None)
    if not np.array_equal(audio.decode(folder/'input'),mix): raise ValueError('mix mismatch')
    x=stems.read_wave(folder/'drums.wav')
    before=report('stem',x,155)
    after=report('stem44',x,155,stems.read_wave(folder/'drums44.wav'))
    isolated=load(next(Path('valid_source').glob('*0008*wav')))[:1323000].mean(1)
    h=drumtrack.high_attacks(isolated,44100)
    print('near isolated',sum(any(abs(t/16000-s/44100)<.025 for s,_ in h) for t in after[len(before):]))
    score=sheets.build(folder/'drums.wav',155,4,words=[])
    chords=score['lead']['chords']
    print(len(chords),Counter(c['label'] for c in chords))
