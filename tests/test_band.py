import unittest
import numpy as np
from backend import drumtrack,guitar,harmony,tonality

class BandTests(unittest.TestCase):
    def test_chromatic(self):
        key=tonality.make_key(0,0)
        def obs(pcs):
            w=np.zeros(12)
            w[pcs]=1/len(pcs)
            return w
        for pitches,target,label,kind in [
            ([5,8,0],[0,4,7],'Fm','modal'),
            ([10,2,5],[0,4,7],'Bb','modal'),
            ([2,6,9,0],[7,11,2],'D7','secondary'),
            ([1,5,8,11],[0,4,7],'Db7','substitute'),
            ([7,11,2,5],[0,4,7],'G7','dominant')]:
            result=harmony.progression([(0,8,obs(pitches)),(8,8,obs(target))],key,[],[])
            self.assertEqual((result[0]['label'],result[0]['kind']),(label,kind))
        for pitches in [[2,6,9,0],[1,5,8,11]]:
            c=harmony.progression([(0,8,obs(pitches)),(8,8,obs([9,0,4]))],key,[],[])
            self.assertNotIn(c[0]['kind'],('secondary','substitute'))
        self.assertEqual(harmony.progression([(0,8,np.zeros(12))],key,[],[])[0]['label'],'?')

    def test_drums(self):
        rng=np.random.default_rng(6)
        x=np.zeros(16000*4)
        t=np.arange(1600)/16000
        kick=.6*np.sin(2*np.pi*65*t)*np.exp(-40*t)
        snare=(.4*np.sin(2*np.pi*210*t)+.14*rng.standard_normal(len(t)))*np.exp(-35*t)
        hat=.18*np.diff(rng.standard_normal(len(t)+1))*np.exp(-90*t)
        for i,y in [(0,kick),(1,hat),(2,snare),(3,hat),(4,kick+hat),(7,kick),(8,snare),(11,hat)]:
            x[i*2000:i*2000+1600]=y
        hits=drumtrack.detect(x,4000)
        self.assertEqual({h['t']:[h['p']]+h['extra'] for h in hits},
                         {0:[36],1:[42],2:[38],3:[42],4:[36,42],7:[36],8:[38],11:[42]})
        self.assertEqual(drumtrack.detect(np.zeros(16000),4000),[])

    @unittest.skipUnless(guitar.PITCH.exists(),'Basic Pitch not installed')
    def test_guitar_model(self):
        x=np.zeros(16000*6,np.float32)
        t=np.arange(16000)/16000
        for j,hz in enumerate([110,220,329.63,440]):
            x[16000*j:16000*(j+1)]=sum(.17*np.sin(2*np.pi*hz*h*t)/h for h in range(1,5))*np.exp(-2*t)
        a=guitar.activations(x,lambda *a:None)
        notes=guitar.transcribe(a,x,120,0)
        self.assertEqual([(n['t'],n['p']) for n in notes],[(0,45),(8,57),(16,64),(24,69)])
        self.assertEqual(guitar.transcribe(a,np.zeros_like(x),120,0),[])

