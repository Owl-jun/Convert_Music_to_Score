import unittest
import numpy as np
from backend import beat_origin

class Origin45Test(unittest.TestCase):
    def test_leading_silence_and_band_entry(self):
        r=16000;t=np.arange(r*5)/r
        voice=np.where(t>=1,.08*np.sin(2*np.pi*220*t),0)
        bass=np.where(t>=2.6,.07*np.sin(2*np.pi*73*t),0)
        other=np.where(t>=2.4,.05*np.sin(2*np.pi*330*t),0)
        info=beat_origin.estimate(voice+bass+other,150,dict(bass=bass,other=other))
        self.assertAlmostEqual(info['firstSignal'],1,delta=.04)
        self.assertAlmostEqual(info['ensembleEntry'],2.6,delta=.04)
        self.assertAlmostEqual(info['leadInBeats'],4,delta=.2)
        self.assertTrue(info['autoApply']);self.assertFalse(info['downbeatVerified'])
    def test_no_lead_or_silence(self):
        r=16000;t=np.arange(r*3)/r
        self.assertEqual(beat_origin.estimate(np.zeros_like(t),120)['firstSignal'],None)
        self.assertEqual(beat_origin.estimate(.1*np.sin(2*np.pi*110*t),120)['offset'],0)
