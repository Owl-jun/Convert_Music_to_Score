import unittest
import numpy as np
from backend import cymbals


def sample(rate, seed, pitch, overlap=False):
    rng=np.random.default_rng(seed)
    t=np.arange(round(rate*.65))/rate
    noise=rng.normal(size=len(t))
    bright=np.diff(noise,prepend=0)
    if pitch==51:
        y=(.19*np.sin(2*np.pi*rng.uniform(2200,3700)*t)+.045*noise)*np.exp(-4*t)
    elif pitch==49:
        y=.12*noise*np.exp(-rng.uniform(2,3.4)*t)
    elif pitch==46:
        y=.11*bright*np.exp(-rng.uniform(7,10)*t)
        y[t>rng.uniform(.17,.24)]=0
    elif pitch==42:
        y=.12*bright*np.exp(-rng.uniform(50,85)*t)
    elif pitch==38:
        y=(.25*np.sin(2*np.pi*210*t)+.12*noise)*np.exp(-31*t)
    elif pitch==0:
        y=np.zeros_like(t)
    if overlap:
        y+=.25*np.sin(2*np.pi*65*t)*np.exp(-29*t)
    return np.pad(y,(round(.25*rate),0))


def score(pitch=42):
    return dict(bpm=120,offset=.125,divisions=8,parts=[dict(notes=[dict(t=2,p=pitch)])])


class CymbalTests(unittest.TestCase):
    def test_model_matching_uses_played_slots(self):
        s=score()
        s['parts'][0]['notes'].extend([dict(t=4,p=36),dict(t=6,p=49),dict(t=8,p=42)])
        model=[dict(start=t,pitch=p) for t,p in [
            (.204,46),(.375,51),(.5,46),(.625,42),(.625,38),(.86,49)]]
        sound=[dict(index=0,time=.22,after=46,before=42),
               dict(index=3,time=.62,after=49,before=42)]
        changes=cymbals.compare(s,sound,model)
        self.assertEqual([(c['index'],c['source']) for c in changes],
                         [(0,'both'),(1,'model'),(3,'conflict')])
        self.assertEqual(changes[-1]['alternatives'],[42])
        self.assertIsNone(changes[1]['before'])
        self.assertNotIn('source',sound[0])

    def test_class_and_silence(self):
        for rate in (16000,44100):
            for p in (42,38,0,46,49,51):
                for seed in range(8):
                    with self.subTest(rate=rate,p=p,seed=seed):
                        x=sample(rate,seed,p,seed%2)
                        got=cymbals.suggest(x,rate,score())
                        self.assertEqual([c['after'] for c in got],[p] if p in (46,49,51) else [])

    def test_roll_and_existing_cymbal(self):
        for rate in (16000,44100):
            x=sample(rate,1,42)
            for i in range(1,7):
                x+=np.roll(sample(rate,i,42),round(rate*i*.0625))
            self.assertFalse(cymbals.suggest(x,rate,score()))
            for p in (46,49,51):
                self.assertFalse(cymbals.suggest(sample(rate,1,49),rate,score(p)))
            self.assertFalse(cymbals.suggest(np.zeros(50),rate,score()))

    def test_add_to_kick(self):
        c=cymbals.suggest(sample(44100,42,49,True),44100,score(36))[0]
        self.assertIsNone(c['before'])
        self.assertEqual(c['after'],49)
