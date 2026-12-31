import copy
import unittest
from backend import bass, audio, notation
from xml.etree import ElementTree as ET


def fixture(bpm=105,offset=.65,sign=1):
    unit=15/bpm
    attacks=[(round((i*4+sign*.4)*unit*audio.RATE),36 if i%2==0 else 38,1.)
             for i in range(1,49)]
    raw=[]
    for i in range(1,49):
        if i==24: continue
        start=offset+(4*i+sign*(.38 if i%3 else .58))*unit
        raw.append(dict(start=start,end=start+unit*1.8,pitch=40))
    return raw,attacks


class BassTiming(unittest.TestCase):
    def test_timing_and_real_rests(self):
        for bpm in (75,105,150,192):
            for sign in (1,-1):
                raw,hits=fixture(bpm,sign=sign)
                before=copy.deepcopy(raw)
                notes,info=bass.aligned_project(raw,bpm,.65,hits)
                self.assertEqual(info['reason'],'aligned')
                self.assertEqual(raw,before)
                self.assertEqual([n['t'] for n in notes],[i*4 for i in range(1,49) if i!=24])
                self.assertTrue(all(n['d']==2 for n in notes))
                score=dict(mode='bass',meter=4,bpm=bpm,parts=[dict(name='Bass',visible=True,notes=notes)])
                measures=ET.fromstring(notation.musicxml(score)).findall('.//measure')
                self.assertIsNotNone(measures[6].find('note/rest'))
                self.assertIsNotNone(measures[3].find('note/pitch'))

    def test_abstain(self):
        raw,hits=fixture()
        for drums in ([],hits[:10],[(t+i*61,p,w) for i,(t,p,w) in enumerate(hits)],
                      [(t-1829,p,w) for t,p,w in hits]):
            notes,info=bass.aligned_project(raw,105,.65,drums)
            self.assertEqual(info['shift'],0)
            self.assertEqual(notes,bass.project(raw,105,.65))
        raw=[dict(start=.65+i*60/105,end=.65+(i+.5)*60/105,pitch=40) for i in range(1,49)]
        self.assertEqual(bass.aligned_project(raw,105,.65,hits)[1]['reason'],'weak')
