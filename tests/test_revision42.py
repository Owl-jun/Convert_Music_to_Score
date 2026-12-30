import unittest
import copy
from backend.keyboard import agreement,score
from backend import notation
import app


class KeyboardTests(unittest.TestCase):
    def test_one_to_one_and_raw(self):
        basic=[dict(start=t,end=1,pitch=p) for t,p in [(0,60),(.02,60),(.02,64),(.5,67)]]
        direct=[dict(start=.03,end=.5,pitch=60),dict(start=.6,end=1,pitch=67)]
        self.assertEqual(agreement(basic,direct),1)
        self.assertEqual(direct[0]['peer'],1)
        self.assertIsNone(direct[1]['peer'])
        raw=copy.deepcopy(basic)
        s=score(basic,'keysBP',120,'stem')
        app.validate(s)
        self.assertIn('<chord/>',notation.musicxml(s))
        chord=s['parts'][0]['notes'][0]
        self.assertEqual(chord['extra'],[64])
        self.assertEqual(chord['rawIndices'],[0,1,2])
        self.assertEqual(chord['d'],4)
        chord['p']=72
        self.assertEqual(raw,basic)

    def test_no_inferred_notes(self):
        s=score([],'keysMT',120,'mix')
        app.validate(s)
        self.assertNotIn('<pitch>',notation.musicxml(s))
        self.assertNotIn('keysMT',app.sheets.MODES)

