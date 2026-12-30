import copy
import unittest
import xml.etree.ElementTree as ET

import numpy as np

from audit44 import fixtures
from backend import bass, harmony, notation, tempo, tonality


class BassTests(unittest.TestCase):
    def test_fixtures(self):
        for name,x,truth in fixtures():
            with self.subTest(name=name):
                raw=bass.detect(x)
                original=copy.deepcopy(raw)
                self.assertEqual(len(raw),len(truth))
                for (t,p,d),n in zip(truth,raw):
                    self.assertEqual(p,n['pitch'])
                    self.assertLessEqual(abs(n['sample']-t*1600),800)
                    self.assertLess(n['start'],n['end'])
                    self.assertEqual(n['sample']/16000,n['start'])
                grid=bass.project(raw,150)
                self.assertEqual([(n['t'],n['p'],n['d']) for n in grid],truth)
                bass.project(raw,75,.25)
                self.assertEqual(raw,original)

    def test_holds_and_bleed(self):
        t=np.arange(32000)/16000
        self.assertFalse(bass.detect(np.zeros_like(t)))
        self.assertFalse(bass.detect(.2*np.sin(2*np.pi*440*t)))
        self.assertFalse(bass.detect(np.random.default_rng(5).normal(0,.03,len(t))))
        for pitch in [23,28,35,43,55,67]:
            y=.11*np.sin(2*np.pi*440*2**((pitch-69)/12)*t)
            self.assertEqual([n['pitch'] for n in bass.detect(y)],[pitch])

    def test_off_grid(self):
        t=np.arange(32000)/16000
        x=np.zeros_like(t)
        starts=[.137,.393,.711,1.027,1.281]
        for start in starts:
            at=round(16000*start)
            x[at:at+3200]=.24*np.sin(2*np.pi*61.735*t[:3200])*np.exp(-7*t[:3200])
        raw=bass.detect(x)
        self.assertEqual(len(raw),5)
        self.assertTrue(all(abs(n['start']-a)<.05 for n,a in zip(raw,starts)))
        self.assertTrue(all(n['pitch']==35 for n in raw))

    def test_rearticulations_without_ties(self):
        _,x,_=next(fixtures())
        notes=bass.project(bass.detect(x),150)
        s=dict(mode='bass',meter=4,parts=[dict(name='Bass',visible=True,notes=notes)])
        xml=ET.fromstring(notation.musicxml(s))
        self.assertEqual(len(xml.findall('.//pitch')),8)
        self.assertFalse(xml.findall('.//tie'))
        self.assertEqual(xml.findtext('.//clef-octave-change'),'-1')
        self.assertEqual(xml.findtext('.//pitch/octave'),'1')

    def test_backbeat_is_not_always_double(self):
        for actual,initial in [(150,75),(75,75),(120,60),(80,160)]:
            hits=[(round(16000*(.123+i*60/actual)),36 if i%2==0 else 38,1) for i in range(32)]
            selected=tempo.alternatives(initial,hits)[0]
            self.assertEqual(selected['bpm'],actual)
            self.assertAlmostEqual(selected['offset'],.123,places=3)
        self.assertTrue(all(n['offset'] is None for n in tempo.alternatives(75,[])))

    def test_parallel_accidentals(self):
        for root in range(12):
            for minor in (0,1):
                key=tonality.make_key(root,minor)
                for pcs,_ in tonality.diatonic(tonality.make_key(root,1-minor)):
                    w=np.zeros(12)
                    w[pcs]=1/3
                    harmony.progression([(0,8,w)],key,[],[])
