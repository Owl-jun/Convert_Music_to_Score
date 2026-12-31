import unittest
from backend import drum_ai,notation
import app


class DrumTokens(unittest.TestCase):
    def test_boundaries(self):
        v=dict(segment=32767,sample_rate=16000,tps=100,events=[
            ('tie',0),('shift',50),('velocity',1),('drum',38),('velocity',0),
            ('drum',46),('EOS',0),('shift',75),('pitch',38)])
        rows=[[[2,3,0,3,1,2,3,5,8,4,3,7,2,5,6,3]],[[0,2,3,1,5]]]
        hits=drum_ai.decode(rows,v,2.4)
        self.assertEqual([(n['start'],n['pitch']) for n in hits],
                         [(.5,38),(.5,46),(.75,46),(32767/16000,38)])
        self.assertEqual(hits[-1]['segment'],1)

    def test_projection_and_agreement(self):
        model=[dict(start=.1,pitch=p) for p in [36,38,42,46,43,45,48,51,55,99]]
        signal=[dict(start=.105,pitch=42),dict(start=.12,pitch=42)]
        drum_ai.compare(model,signal)
        self.assertEqual(sum('modelStart' in n for n in signal),1)
        self.assertNotIn('acousticStart',model[3])
        s=drum_ai.project(model,120)
        app.validate(s)
        xml=notation.musicxml(s)
        # Unconfirmed low toms are suppressed in the score, retained in evidence.
        self.assertEqual(xml.count('<unpitched>'),7)
        self.assertEqual(len(s['parts'][0]['notes'][0]['evidence']),9)
        self.assertIn('circle-x',xml)
        self.assertEqual(model[-1]['pitch'],99)
        self.assertEqual(list(drum_ai.pairs([.1,.15],[.05,.145])),[(0,0),(1,1)])
