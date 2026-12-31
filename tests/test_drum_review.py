import unittest
import json
import uuid
import shutil
import numpy as np
import app
from backend import audio, drum_review, drumtrack


def fixture():
    x=np.zeros(16*16000)
    t=np.arange(6000)/16000
    notes=[]
    for i,(pitch,hz,decay) in enumerate([(36,90,36),(36,90,35),(36,90,38),
                                         (41,90,28),(41,90,13),(41,117,27),
                                         (41,90,28),(41,90,28)]):
        at=round((.25+2*i+.003*(i%3))*16000)
        y=(.23+i*.04)*np.sin(2*np.pi*(hz*t+.95*(1-np.exp(-32*t))))*np.exp(-decay*t)
        x[at:at+len(y)]=y
        notes.append(dict(t=i*16,d=4,p=pitch,extra=[36] if i==6 else [42]))
    notes.insert(7,dict(t=111,d=1,p=47))
    return x,dict(mode='drums',meter=4,bpm=120,offset=.25,separated=True,
                  parts=[dict(visible=True,name='Drums',notes=notes)])


class Review(unittest.TestCase):
    def test_repeat_and_protections(self):
        x,s=fixture()
        before=json.dumps(s)
        self.assertEqual([c['index'] for c in drum_review.suggest(x,s)],[3])
        self.assertEqual(json.dumps(s),before)
        self.assertFalse(drum_review.suggest(np.zeros_like(x),s))
        s['parts'][0]['notes'][0]['p']=38
        self.assertFalse(drum_review.suggest(x,s))

    def test_confirmed_samples(self):
        x,s=fixture()
        changes=drum_review.suggest(x,s,{0:41})
        self.assertEqual([c['index'] for c in changes],[0,1,2])
        self.assertTrue(all(c['after']==41 for c in changes))
        self.assertFalse(drum_review.suggest(x,s,{0:36,1:41})[1:])
        with self.assertRaises(ValueError):
            drum_review.suggest(x,s,{6:36})

    def test_real_detector_synthetic_decay(self):
        x,s=fixture()
        raw=drumtrack.raw_hits(x[:8*16000])
        self.assertEqual([p for _,p,_ in sorted(raw)],[36,36,36,41])
        s['parts'][0]['notes']=s['parts'][0]['notes'][:4]
        self.assertEqual([c['after'] for c in drum_review.suggest(x,s)],[36])

    def test_read_only_api(self):
        x,s=fixture()
        root=app.root
        app.root=root.parent/('review-test-'+str(uuid.uuid4()))
        d=app.root/str(uuid.uuid4())
        d.mkdir(parents=True)
        try:
            audio.save(d/'drums.wav',x)
            app.write(d,dict(revision=7,status='ready',variants=dict(drums=s)))
            old=(d/'state.json').read_bytes()
            c=app.app.test_client()
            url='/projects/'+d.name+'/drum-review'
            def query(**opts):
                return c.post(url,headers={'X-Local':'1'},json=dict(score=s,**opts))
            self.assertEqual(query(revision=6).status_code,409)
            self.assertEqual(query(revision=7,references=[dict(index=0,pitch=50)]).status_code,400)
            self.assertEqual(query(revision=7).json['changes'][0]['index'],3)
            self.assertEqual((d/'state.json').read_bytes(),old)
        finally:
            tmp=app.root
            app.root=root
            shutil.rmtree(tmp)
