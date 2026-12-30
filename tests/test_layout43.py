import unittest
import xml.etree.ElementTree as ET
from backend import notation

class Layout43Tests(unittest.TestCase):
    def test_four_bars_and_balanced_pages(self):
        for mode in ('lead','piano','bass','guitar','drums','keysBP','keysMT'):
            part=dict(name='Part',visible=True,notes=[dict(t=0,d=1,p=36 if mode=='drums' else 60)])
            parts=[part,dict(name='LH',visible=True,notes=[])] if mode=='piano' else [part]
            score=dict(mode=mode,meter=4,bpm=100,length=87*16,parts=parts)
            rows=6 if mode=='piano' else 8
            root=ET.fromstring(notation.musicxml(score))
            for track in root.findall('part'):
                measures=track.findall('measure')
                breaks=[i for i,m in enumerate(measures) if m.find('print') is not None]
                self.assertEqual(breaks,list(range(4,87,4)))
                page_rows=[i//4 for i,m in enumerate(measures) if m.find('print') is not None and m.find('print').get('new-page')=='yes']
                self.assertEqual(set(page_rows),notation.balanced_page_breaks(22,rows))
                sizes=[b-a for a,b in zip([0]+page_rows,page_rows+[22])]
                self.assertLessEqual(max(sizes),rows)
                self.assertLessEqual(max(sizes)-min(sizes),1)
    def test_short_page(self):
        self.assertEqual(notation.balanced_page_breaks(1,7),set())
        self.assertEqual(notation.balanced_page_breaks(8,7),{4})
