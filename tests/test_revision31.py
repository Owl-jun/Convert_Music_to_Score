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


class LiveTests(unittest.TestCase):
    def test_signed_lag_and_silence(self):
        from revision31.live import correlation
        import numpy as np
        x = np.zeros(200)
        x[30] = 1
        self.assertEqual(correlation(-np.roll(x,7),x,15)[0],7)
        self.assertLess(correlation(-np.roll(x,7),x,15)[1],-.99)
        self.assertIsNone(correlation(x,x*0,15))

    def test_program_filter(self):
        v = dict(events=[('tie',0),('program',40),('velocity',1),
                         ('pitch',55),('shift',50),('velocity',0),('EOS',0),
                         ('program',29)],tps=100,programs={'40':[40,'Strings'],
                         '29':[30,'Guitar']},segment=32767,sample_rate=16000)
        rows = [[[0,p,2,3,4,5,3,6] for p in (1,7)]]
        events = trace(rows,v)
        self.assertEqual([e['rawProgram'] for e in events if e['action']=='on'],[40,29])
        self.assertEqual([n['program'] for n in decode(rows,v,2)],[30])
        self.assertEqual(signature(independent(events,2,v)),signature(decode(rows,v,2)))
