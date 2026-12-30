import unittest
from revision31.infer import ordered
from revision31.check import trace, independent, signature
from revision3.direct import decode


class IntegrationTests(unittest.TestCase):
    def test_eligibility(self):
        cases = [dict(id=s,stage=s) for s in ('band','piano','duo','guitar')]
        with self.assertRaises(ValueError):
            ordered(dict(kind='synthetic',cases=cases))
        self.assertEqual([c['stage'] for c in ordered(dict(kind='user-stem',cases=cases))],
                         ['guitar','piano','duo','band'])

    def test_raw_group_and_rollover(self):
        v = dict(events=[('tie',0),('program',27),('shift',50),('velocity',1),
                         ('pitch',55),('velocity',0),('EOS',0)],tps=100,
                 programs={'27':[24,'clean']},segment=32767,sample_rate=16000)
        rows = [[[0,1,2,3,4,6]],[[1,4,0,2,5,4,6]]]
        events = trace(rows,v)
        notes = independent(events,4,v)
        self.assertEqual(signature(notes),signature(decode(rows,v,4)))
        self.assertEqual(notes[0]['rawProgram'],27)
        self.assertEqual(notes[0]['program'],24)
        self.assertAlmostEqual(notes[0]['end'],32767/16000+.5)
        self.assertEqual(notes[0]['start'],.5)

