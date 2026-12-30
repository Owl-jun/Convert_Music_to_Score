import unittest
from copy import deepcopy
from unittest.mock import patch
from io import BytesIO
from pathlib import Path
import wave
import numpy as np

from backend import sheets, vocal, guitar, drumtrack
from backend.timing import TempoMap, project
from revision3.direct import decode


class TimingTests(unittest.TestCase):
    def test_tempo_and_overlaps(self):
        tempo = TempoMap([(0,120),(1,60),(3,180)],.25)
        for t in (-1,0,.999,1,1.7,3,4):
            self.assertAlmostEqual(tempo.seconds(tempo.beat(t)),t)
        raw = [dict(instrument='guitar',start=a,end=b,pitch=p)
               for a,b,p in [(.5,3,55),(.51,1.1,59),(.52,1.2,55)]]
        before = deepcopy(raw)
        score = project(raw,tempo)
        self.assertEqual(raw,before)
        self.assertEqual([x['sourceIndex'] for x in score],[0,1,2])
        self.assertEqual(score[0]['duration'],24)
        self.assertEqual(score[0]['end'],3)
        self.assertNotEqual(score[1]['end'], score[2]['end'])
        with self.assertRaises(ValueError):
            TempoMap([(0,120),(0,100)])

    def test_lyrics_do_not_retrigger(self):
        notes = [dict(t=0,d=12,p=60,source='vocals'),dict(t=12,d=2,p=60,source='other')]
        words = [dict(start=0,end=1,text='가사'),dict(start=1.5,end=1.75,text='쉼')]
        display = vocal.annotate(notes,words,120,0)
        self.assertEqual(len(display),2)
        self.assertEqual(display[0]['lyric'],'가사')
        self.assertEqual(len(display[0]['lyricAnchors']),2)
        self.assertNotIn('lyric',notes[0])
        self.assertNotIn('lyric',display[1])
        buffer = BytesIO()
        with wave.open(buffer,'wb') as f:
            f.setparams((1,2,16000,0,'NONE',''))
            f.writeframes(bytes(64000))
        reader = wave.open
        with patch.object(wave,'open',side_effect=lambda *_:reader(BytesIO(buffer.getvalue()),'rb')), \
             patch.object(sheets.stems,'read_wave',return_value=np.zeros(32000)), \
             patch.object(vocal,'lead_line',return_value=notes):
            a,b = [sheets.build(Path('mix.wav'),120,4,words=w) for w in ([],words)]
        for key in ('piano','guitar','drums','bass'):
            self.assertEqual(a[key],b[key])
        self.assertEqual(a['lead']['chords'],b['lead']['chords'])
        self.assertEqual(b['lead']['parts'][0]['notes'],display)

    def test_sample_times(self):
        a = np.zeros((2,50,88))
        a[0,10:30,39] = .8
        a[1,10,39] = .9
        raw = guitar.raw_notes(a,np.ones(16000))
        self.assertAlmostEqual(raw[0]['start'],10*256/22050)
        before = deepcopy(raw)
        for bpm in (60,140):
            self.assertTrue(guitar.score_events(raw,bpm,0))
        self.assertEqual(raw,before)
        hits = [(100,36,1.),(120,42,1.)]
        self.assertEqual(len(drumtrack.quantize(hits,4000)),1)
        self.assertEqual(hits[1][0],120)

    def test_tie_across_windows(self):
        vocab = dict(segment=200,sample_rate=100,tps=100,programs={'24':[24,'clean']},
                     events=[('tie',0),('program',24),('velocity',1),('pitch',60),
                             ('shift',50),('velocity',0),('EOS',0)])
        result = decode([[[0,4,1,2,3,6]],[[1,3,0,4,5,3,6]]],vocab,4)
        self.assertEqual(len(result),1)
        self.assertEqual((result[0]['start'],result[0]['end']),(.5,2.5))

