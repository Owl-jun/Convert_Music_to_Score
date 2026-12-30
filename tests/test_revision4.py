import unittest
from pathlib import Path
import tempfile
import numpy as np
from backend import audio, drumtrack, harmony, notation, sheets


def tones(*midi):
    t=np.arange(8000)/16000
    return sum(.12*np.sin(2*np.pi*440*2**((p-69)/12)*t) for p in midi)


class Revision4(unittest.TestCase):
    def test_native_coincident_attack(self):
        t=np.arange(4410)/44100
        snare=(.4*np.sin(2*np.pi*205*t)+.08*np.random.default_rng(4).normal(size=len(t)))*np.exp(-34*t)
        hat=.6*np.sin(2*np.pi*11300*t)*np.exp(-60*t)
        def attacks(signal):
            return drumtrack.high_attacks(np.pad(signal,(11025,11025)),44100)
        self.assertEqual(attacks(snare),[])
        self.assertEqual(attacks(hat*0),[])
        raw=[(4000,38,2.)]
        merged=drumtrack.supplement(raw,attacks(snare+hat),44100)
        self.assertEqual(len(raw),1)
        self.assertEqual(len(merged),2)
        self.assertEqual(drumtrack.supplement(merged,attacks(hat),44100),merged)
        notes=drumtrack.quantize(merged,4000)
        self.assertEqual(notes,[dict(t=2,d=2,p=38,extra=[42])])
        score=dict(mode='drums',meter=4,parts=[dict(name='Kit',visible=True,notes=notes)])
        self.assertIn('<notehead>x',notation.musicxml(score))

    def test_supported_chords(self):
        for pitches,bass,expected in [
            ((60,64,67),40,'C/E'),((60,62,67),48,'Csus2'),((60,65,67),48,'Csus4'),
            ((60,62,64,67),48,'Cadd9'),((60,64,67,71),48,'Cmaj7'),
            ((60,62,64,67,70),48,'C9'),((60,62,63,67,70),48,'Cm9')]:
            with self.subTest(expected=expected):
                w=sheets.chroma(tones(*pitches))
                got=harmony.progression([(0,4,w)],None,[],[dict(t=0,d=4,p=bass)])[0]
                self.assertEqual(got['label'],expected)
                self.assertGreater(got['coverage'],.9)
        w=sheets.chroma(tones(60,64,67)+.04*tones(62))
        self.assertEqual(harmony.progression([(0,4,w)],None,[],[])[0]['label'],'C')

    def test_change_and_cadence(self):
        Path('data').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir='data') as folder:
            path=Path(folder)/'mix.wav'
            audio.save(path,np.concatenate([tones(55,59,62,65),tones(60,64,67)]))
            score=sheets.build(path,120,4,key_id=0)['lead']
            self.assertEqual([c['t'] for c in score['chords']],[0,4])
            self.assertEqual(score['chords'][0]['kind'],'dominant')
            self.assertIn('G7',notation.musicxml(score))

