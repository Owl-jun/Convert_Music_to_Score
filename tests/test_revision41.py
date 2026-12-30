import unittest
import numpy as np
from backend import drumtrack,notation,sheets
import app


class KitTests(unittest.TestCase):
    def test_resonances(self):
        t=np.arange(8000)/16000
        noise=np.random.default_rng(41).normal(size=len(t))
        snare=(.25*np.sin(2*np.pi*215*t)+.22*noise)*np.exp(-42*t)
        for hz,p in [(90,41),(115,45),(145,47),(178,50)]:
            tom=.52*np.sin(2*np.pi*(hz*t+.95*(1-np.exp(-32*t))))*np.exp(-13*t)
            for extra in [0,snare]:
                raw=drumtrack.raw_hits(np.pad(tom+extra,(4000,0)))
                pitches={n for _,n,_ in raw}
                self.assertEqual(pitches,{p,38} if isinstance(extra,np.ndarray) else {p})
                self.assertEqual(len(drumtrack.quantize(raw,4000)),1)

    def test_metal(self):
        t=np.arange(8000)/16000
        noise=np.diff(np.random.default_rng(8).normal(size=len(t)+1))
        for y,p in [(noise*np.exp(-90*t),42),
                    ((noise*.15+np.sin(2*np.pi*3300*t))*np.exp(-4*t),51),
                    (noise*np.exp(-4*t),49)]:
            raw=drumtrack.raw_hits(np.pad(y,(4000,0)))
            self.assertEqual({k for _,k,_ in raw if k in (42,49,51)},{p})

    def test_staff(self):
        notes=[dict(t=i*2,d=2,p=p) for i,p in enumerate(sheets.DRUMS)]
        s=dict(mode='drums',bpm=120,meter=4,parts=[dict(name='Kit',visible=True,notes=notes)])
        app.validate(s)
        self.assertEqual(len(set(sheets.DRUMS.values())),len(notes))
        self.assertEqual(notation.musicxml(s).count('<notehead>x'),3)

