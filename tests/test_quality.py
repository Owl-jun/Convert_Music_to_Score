import unittest
import numpy as np
from backend.sheets import piano_arrangement
from quality.metrics import evaluate,match,separation

def note(t,inst='guitar',p=60):
    return dict(start=t,end=t+.2,pitch=p,instrument=inst)

class QualityTests(unittest.TestCase):
    def test_copy(self):
        n=dict(t=0,d=2,p=60)
        hands=piano_arrangement([n],[n])
        hands[1]['notes'][0]['p']=48
        self.assertEqual(n['p'],60)
        with self.assertRaises(ValueError): evaluate([],hands[0]['notes'])
    def test_onset_offset(self):
        self.assertEqual(len(match([note(.05),note(.10)],[note(.06),note(.01)])),2)
        self.assertFalse(match([note(0)],[note(.051)]))
        self.assertFalse(match([note(0)],[note(0,p=61)]))
        self.assertTrue(match([note(0)],[note(.05)],True))
        self.assertFalse(match([note(0)],[dict(note(0),end=.251)],True))
        self.assertTrue(match([dict(note(0),end=1)],[dict(note(0),end=1.2)],True))
    def test_unison(self):
        a,b=note(0),note(0,'piano')
        self.assertEqual(evaluate([a,b],[a,b])['macro'],1)
        self.assertEqual(evaluate([a],[a,b])['confusion']['duplicate:guitar->piano'],1)
        self.assertEqual(evaluate([a],[b])['confusion']['guitar->piano'],1)
        self.assertEqual(evaluate([a],[a,a])['parts']['guitar']['onset']['fp'],1)
        self.assertIsNone(evaluate([],[])['macro'])
    def test_drums(self):
        r=[dict(instrument='drums',start=0,drum=k) for k in ('kick','hat','snare')]
        self.assertEqual(evaluate(r,r[:2],['drums'])['parts']['drums']['coreMacro'],2/3)
    def test_separation(self):
        x=np.array([1.,-1,1,-1])
        b=np.array([1.,1,-1,-1])
        m=separation(x,x+.1*b,x+b,b)
        self.assertAlmostEqual(m['si_sdri'],20)
        self.assertAlmostEqual(m['bleed_db'],-20)
        self.assertIsNone(separation(x,x,x,x)['bleed_db'])
        self.assertIsNone(separation(0*x,x,x,b)['si_sdri'])

