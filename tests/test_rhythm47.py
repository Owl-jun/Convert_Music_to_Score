import unittest
import xml.etree.ElementTree as ET
import numpy as np
import app
from backend import drumtrack, drum_ai, notation


class RhythmTests(unittest.TestCase):
    def test_low_end(self):
        t=np.arange(8000)/16000
        tom=.52*np.sin(2*np.pi*(115*t+.95*(1-np.exp(-32*t))))*np.exp(-13*t)
        kick=np.sin(2*np.pi*55*t)*np.exp(-25*t)
        for x,want in [(kick,{36}),(tom,{45}),(tom+.45*kick,{45}),(tom+.7*kick,{36,45})]:
            hits=drumtrack.raw_hits(np.pad(x,(4000,0)))
            self.assertEqual({p for _,p,_ in hits},want)

    def test_ai_conflict(self):
        for support,want in [([],[36]),([45],[45]),([36],[36]),([36,45],[36,45])]:
            model=[dict(start=.5,pitch=p) for p in (36,45,42)]
            drum_ai.compare(model,[dict(start=.51,pitch=p) for p in support])
            n=drum_ai.project(model,120)['parts'][0]['notes'][0]
            self.assertEqual([n['p'],*n['extra']],sorted(want+[42]))
            self.assertEqual(len(n['rawIndices']),3)

    def test_roll(self):
        t=np.arange(600)/16000
        hat=np.diff(np.random.default_rng(1).normal(size=601))*np.exp(-95*t)
        for bpm in (90,120,150,180):
            x=np.zeros(32000)
            for i in range(8,16):
                j=round(i*120000/bpm)
                x[j:j+600]=hat
            beat,notes=drumtrack.project(drumtrack.raw_hits(x),480000/bpm)
            self.assertEqual(beat,8,bpm)
            self.assertEqual([n['t'] for n in notes],list(range(8,16)),bpm)
            score=dict(mode='drums',meter=4,bpm=bpm,divisions=beat,
                       parts=[dict(name='Kit',visible=True,notes=notes)])
            app.validate(score)
            xml=ET.fromstring(notation.musicxml(score))
            self.assertEqual(sum(int(d.text) for d in xml.iter('duration')),32)
            self.assertEqual(len(xml.findall(".//beam[@number='3']")),8)
            self.assertEqual([n.text for n in xml.iter('type')].count('32nd'),8)
            self.assertIn('<svg',notation.render(score,'Roll',True))

    def test_sparse_or_jittered(self):
        beat,notes=drumtrack.project([(0,42,1),(1000,42,1),(2000,42,1),(1010,38,1)],4000)
        self.assertEqual((beat,notes[1]['p'],notes[1]['extra']),(8,38,[42]))
        for ticks in ([0,1],[0,2.1,4,6.1],[0,1.33,2.67,4],[0,1,2.5]):
            beat,_=drumtrack.project([(t*1000,42,1) for t in ticks],4000)
            self.assertEqual(beat,4)
        score=drum_ai.project([dict(start=t/8,pitch=36) for t in (0,3,4,8,12)],120)
        xml=notation.musicxml(score)
        self.assertNotIn('<rest',xml)
        self.assertIn('<type>eighth</type><dot/>',xml)

    def test_syncopation(self):
        notes=[dict(t=0,d=6,p=60),dict(t=6,d=1,p=61),dict(t=7,d=3,p=62),dict(t=10,d=2,p=63)]
        score=dict(mode='bass',meter=4,bpm=120,parts=[dict(name='Bass',visible=True,notes=notes)])
        root=ET.fromstring(notation.musicxml(score))
        self.assertEqual([int(n.text) for n in root.iter('duration')],[6,1,1,2,2,4])
        self.assertEqual([n.get('type') for n in root.iter('tie')],['start','stop'])
        self.assertEqual([b.text for b in root.findall(".//beam[@number='1']")],
                         ['begin','end','begin','end'])
