import unittest
import numpy as np
from backend import beat_origin

class Origin45Test(unittest.TestCase):
    def test_entry_at_frame_boundary(self):
        for rate in (16000, 44100):
            for ms in (80, 100, 1000, 1200):
                with self.subTest(rate=rate, ms=ms):
                    t=np.arange(rate*2)/rate
                    x=np.where(t>=ms/1000, .1*np.sin(2*np.pi*220*t), 0)
                    info=beat_origin.estimate(x, rate=rate)
                    self.assertEqual(info['firstSignal'], ms/1000)
                    self.assertEqual(info['autoApply'], ms>=100)
                    self.assertEqual(info['offset'], (ms-10)/1000 if ms>=100 else 0)

    def test_entry_preserves_quiet_attack_and_skips_isolated_tick(self):
        x=np.zeros(32000)
        x[100]=.5
        x[15680:16000]=.005
        x[16000:]=.1
        self.assertEqual(beat_origin.audible_entry(x), .98)

    def test_leading_silence_and_band_entry(self):
        r=16000;t=np.arange(r*5)/r
        voice=np.where(t>=1,.08*np.sin(2*np.pi*220*t),0)
        bass=np.where(t>=2.6,.07*np.sin(2*np.pi*73*t),0)
        other=np.where(t>=2.4,.05*np.sin(2*np.pi*330*t),0)
        info=beat_origin.estimate(voice+bass+other,150,dict(bass=bass,other=other))
        self.assertAlmostEqual(info['firstSignal'],1,delta=.04)
        self.assertAlmostEqual(info['ensembleEntry'],2.6,delta=.04)
        self.assertAlmostEqual(info['leadInBeats'],4,delta=.2)
        self.assertTrue(info['autoApply']);self.assertFalse(info['downbeatVerified'])
    def test_no_lead_or_silence(self):
        r=16000;t=np.arange(r*3)/r
        self.assertEqual(beat_origin.estimate(np.zeros_like(t),120)['firstSignal'],None)
        self.assertEqual(beat_origin.estimate(.1*np.sin(2*np.pi*110*t),120)['offset'],0)

    def test_phase_is_lifted_to_audible_region(self):
        self.assertEqual(beat_origin.phase_origin(.277,150,1.0),1.077)
        self.assertEqual(beat_origin.phase_origin(.2,150,1.0),1.0)
        self.assertIsNone(beat_origin.phase_origin(.0,150,1.0))

    def test_new_upload_uses_origin_without_modifying_source(self):
        import app, io, wave, hashlib
        from pathlib import Path
        r=16000;t=np.arange(6*r)/r
        x=np.where(t>=1,.15*np.sin(2*np.pi*110*t),0)
        buf=io.BytesIO()
        with wave.open(buf,'wb') as w:
            w.setparams((1,2,r,0,'NONE',''));w.writeframes((x*32760).astype('<i2').tobytes())
        blob=buf.getvalue(); old=app.root
        root=old.parent/('origin45-test-'+str(app.uuid.uuid4()));root.mkdir()
        app.root=root
        try:
            c=app.app.test_client()
            response=c.post('/projects',headers={'X-Local':'1'},data={'file':(io.BytesIO(blob),'leading.wav')})
            self.assertEqual(response.status_code,202)
            url='/projects/'+response.json['id']
            app.pool.submit(lambda:None).result(timeout=20)
            state=c.get(url).json
            self.assertEqual(state['status'],'ready',state)
            self.assertEqual(state['score']['offset'],.99)
            self.assertEqual(state['detectedStart']['firstSignal'],1)
            self.assertEqual((root/response.json['id']/'input').read_bytes(),blob)
            pulse=c.get(url+'/pulse').json
            self.assertEqual(pulse['origin']['offset'],.99)
        finally:
            app.pool.submit(lambda:None).result(timeout=20);app.root=old
            app.shutil.rmtree(root)
