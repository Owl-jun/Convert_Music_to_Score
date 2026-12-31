import unittest
import copy
import numpy as np
from xml.etree import ElementTree as ET
from backend import bass, bass_review, notation
from audit44 import fixtures


def make_score(raw):
    return dict(mode='bass',meter=4,bpm=150,offset=0,
                parts=[dict(name='Bass',visible=True,notes=bass.project(raw,150))])


class BassReview(unittest.TestCase):
    def test_weak_beat_only(self):
        raw=[dict(start=t/10,end=(t+2)/10,pitch=36) for t in (3,7,11,15)]
        score=make_score(raw)
        old=copy.deepcopy(score)
        xml=ET.fromstring(notation.musicxml(score))
        self.assertEqual(score,old)
        self.assertEqual([int(n.findtext('duration')) for n in xml.findall('.//note')
                          if n.find('pitch') is not None],[2,1,1,2,1,1])
        self.assertEqual(len(xml.findall(".//tie[@type='start']")),2)
        for m in xml.iter('measure'):
            self.assertEqual(sum(int(d.text) for d in m.iter('duration')),16)

    def test_hold_and_spill(self):
        for name,x,truth in fixtures():
            raw=bass.detect(x)
            self.assertEqual(bass_review.suggest(x,raw,make_score(raw)),[],name)

    def test_release_guards(self):
        x=np.zeros(32000)
        x[4800:6800]=.2*np.sin(np.arange(2000)*.04)
        raw=[dict(start=.3,end=.455,pitch=36,periodicity=.99),dict(start=.6,end=.8,pitch=36)]
        score=make_score(raw)
        old=copy.deepcopy(score)
        self.assertEqual(bass_review.suggest(x,raw,score)[0]['kind'],'mute')
        self.assertEqual(score,old)
        x[7000:8000]=.2*np.sin(np.arange(1000)*.04)
        self.assertFalse(bass_review.suggest(x,raw,score))
        raw[0]['end']=.545
        self.assertFalse(bass_review.suggest(x,raw,score))
        raw[1]['start']=.57
        change=bass_review.suggest(x,raw,score)[0]
        self.assertEqual((change['kind'],change['duration']),('join',3))
        score['parts'][0]['notes'][0]['p']=37
        self.assertFalse(bass_review.suggest(x,raw,score))

    def test_reattack(self):
        t=np.arange(32000)/16000
        x=(.16*np.sin(2*np.pi*82*t)+.03*np.sin(2*np.pi*328*t))
        raw=[dict(start=.2,end=.8,pitch=40)]
        score=make_score(raw)
        self.assertFalse(bass_review.suggest(x,raw,score))
        changes=bass_review.suggest(x*np.where(t<.4,.5,1),raw,score)
        self.assertEqual(changes[0]['cuts'],[4])
