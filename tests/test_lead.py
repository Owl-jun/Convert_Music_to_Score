import unittest
import xml.etree.ElementTree as ET
import numpy as np
from backend import tonality,vocal,notation

class LeadTests(unittest.TestCase):
    def test_every_degree(self):
        for i in range(24):
            key=tonality.make_key(i%12,i//12)
            degrees=list(tonality.diatonic(key))
            self.assertEqual(len(degrees),7)
            for pcs,symbol in degrees:
                w=np.zeros(12)
                w[pcs]=1/3
                self.assertEqual(tonality.triad(w,key),symbol)
        key=tonality.make_key(4,0)
        self.assertEqual([label for _,label in tonality.diatonic(key)],
                         ['E','F#m','G#m','A','B','C#m','D#dim'])
        w=np.zeros(12)
        w[[0,4,7]]=1/3
        self.assertEqual(tonality.triad(w,key),'?')

    def test_lyrics(self):
        notes=[dict(t=0,d=4,p=65,source='other'),dict(t=4,d=20,p=60,source='vocals')]
        vocal.align(notes,[dict(start=1,end=1.5,text='간주'),dict(start=1.5,end=2,text='가사')],120,1)
        self.assertNotIn('lyric',notes[0])
        self.assertEqual([n.get('lyric') for n in notes[1:]],['가','사'])
        sheet=dict(mode='lead',meter=4,bpm=120,parts=[dict(name='lead',visible=True,notes=notes)])
        xml=ET.fromstring(notation.musicxml(sheet))
        self.assertEqual([t.text for t in xml.findall('.//lyric/text')],['가','사'])
        for n in xml.iter('note'):
            if n.find("tie[@type='stop']") is not None:
                self.assertIsNone(n.find('lyric'))

    def test_vocal_pitch_and_instrumental(self):
        t=np.arange(16000)/16000
        x=.1*np.sin(2*np.pi*220*t)
        x[8000:]=0
        result=vocal.lead_line(x,[dict(t=0,d=8,p=72)],4000)
        self.assertEqual([(n['p'],n['source']) for n in result],[(57,'vocals'),(72,'other')])

