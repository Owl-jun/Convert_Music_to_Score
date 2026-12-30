import io,tempfile,subprocess,time,unittest
from pathlib import Path
import app
from backend.notation import musicxml
import xml.etree.ElementTree as ET

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=Path("data")/str(app.uuid.uuid4())
        self.tmp.mkdir(parents=True)
        self.old=app.root
        app.root=self.tmp.resolve()
        self.c=app.app.test_client()
    def tearDown(self):
        app.pool.submit(lambda:None).result()
        app.root=self.old
        app.shutil.rmtree(self.tmp)
    def upload(self,data,name):
        from werkzeug.test import EnvironBuilder
        builder=EnvironBuilder(path='/projects',method='POST',headers={'X-Local':'1'},data={'file':(io.BytesIO(data),name)})
        env=builder.get_environ()
        try:
            r=self.c.open(env)
        finally:
            env['wsgi.input'].close()
            builder.close()
        url='/projects/'+r.json['id']
        app.pool.submit(lambda:None).result(timeout=20)
        return url,self.c.get(url).json
    def test_formats(self):
        for ext in ['wav','mp3','flac','mp4']:
            path=app.root/('tone.'+ext)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1',str(path)],check=True)
            url,s=self.upload(path.read_bytes(),path.name)
            self.assertEqual(s['status'],'ready',s)
            self.assertEqual(s['score']['parts'][1]['notes'][0]['p'],69)
            self.assertEqual(self.upload(path.read_bytes(),path.name)[0],url)
            with self.c.get(url+'/1.wav') as r: self.assertEqual(r.data[:4],b'RIFF')
            self.assertIn(b'<svg',self.c.get(url+'/preview').data)
            self.assertEqual(self.c.delete(url,headers={'X-Local':'1'}).status_code,200)
            self.assertFalse((app.root/url.split('/')[-1]).exists())
    def test_invalid(self):
        self.assertEqual(self.upload(b'bad','x.wav')[1]['status'],'failed')
        self.assertEqual(self.c.post('/projects').status_code,403)
        self.assertEqual(self.c.get('/projects/../input').status_code,404)


    def test_revision(self):
        import numpy as np
        from backend.audio import RATE, save
        t=np.arange(30*RATE)/RATE
        path=self.tmp/'signal.wav'
        save(path,.2*(np.sin(2*np.pi*110*t)+np.sin(2*np.pi*440*t))*(t%2<1))
        url,s=self.upload(path.read_bytes(),'test.wav')
        raw=app.root/s['id']/'raw.json'
        before=raw.read_bytes()
        score=s['score']
        score['parts'][1]['visible']=False
        score['parts'][0]['notes'][0].update(p=47,d=19)
        notes=score['parts'][0]['notes']
        notes[1:]=[n for n in notes[1:] if n['t']>=19]
        doc=ET.fromstring(musicxml(score))
        self.assertEqual(len(doc.findall('part')),1)
        for m in doc.iter('measure'):
            self.assertEqual(sum(int(t.text) for t in m.iter('duration')),16)
        def patch():
            return self.c.patch(url,json=s,headers={'X-Local':'1'}).status_code
        self.assertEqual(patch(),200)
        self.assertEqual(patch(),409)
        self.assertEqual(self.c.get(url).json['score'],score)
        self.assertEqual(raw.read_bytes(),before)

    def test_cancel(self):
        from threading import Event
        gate=Event()
        app.pool.submit(gate.wait,3)
        headers={'X-Local':'1'}
        try:
            r=self.c.post('/projects',headers=headers,data={'file':(io.BytesIO(b'bad'),'x.wav')})
            url='/projects/'+r.json['id']
            self.assertEqual(self.c.post(url,headers=headers).json['status'],'cancelled')
        finally:
            gate.set()
        app.pool.submit(lambda:None).result()
        self.assertEqual(self.c.get(url).json['status'],'cancelled')
    def test_silence(self):
        import numpy as np
        self.assertEqual(app.audio.detect(np.zeros(16000)),[])
    def test_sheets(self):
        import numpy as np
        from backend import sheets
        t=np.arange(16000)/16000
        chord=sum(.14*np.sin(2*np.pi*f*t) for f in [130.81,164.81,196,523.25])
        self.assertEqual(sheets.harmony(chord),'C')
        self.assertEqual(sheets.bass_line(chord,4000),[dict(t=0,d=8,p=48)])
        self.assertEqual(sheets.harmony(.3*np.sin(2*np.pi*440*t)),'?')
        self.assertEqual(sheets.melody_line(.3*np.sin(2*np.pi*440*t),4000),[dict(t=0,d=8,p=69)])
        self.assertEqual(sheets.percussion(np.zeros(16000),4000),[])
        sample=app.root/'fixture.wav'
        app.audio.save(sample,np.tile(chord,4))
        url,original=self.upload(sample.read_bytes(),'fixture.wav')
        h={'X-Local':'1'}
        opts=dict(bpm=120,meter=4,offset=0,revision=0)
        self.assertEqual(self.c.post(url+'/sheets',headers=h,json=opts).status_code,202)
        app.pool.submit(lambda:None).result()
        state=self.c.get(url).json
        self.assertEqual(state['sheetStatus'],'ready')
        self.assertEqual(set(state['variants']),set(sheets.MODES))
        for mode,s in state['variants'].items():
            app.validate(s)
            doc=ET.fromstring(musicxml(s))
            for m in doc.iter('measure'):
                self.assertEqual(sum(int(n.findtext('duration')) for n in m.findall('note') if n.find('chord') is None),16)
            self.assertIn(b'<svg',self.c.get(url+'/preview?mode='+mode).data)
        lead=state['variants']['lead']
        lead['chords'][0]['label']='Cmaj7'
        self.assertEqual(self.c.patch(url,headers=h,json=dict(score=lead,revision=1)).status_code,200)
        self.assertIn(b'Cmaj7',self.c.get(url+'/preview?mode=lead').data)
        self.assertEqual(self.c.get(url).json['score'],original['score'])
        self.assertEqual(self.c.get(url).json['variants']['piano']['chords'][0]['label'],'C')

    def test_bpm_and_migration(self):
        import numpy as np
        from backend.tempo import estimate
        rate=app.audio.RATE
        self.assertIsNone(estimate(np.zeros(rate*10)))
        self.assertIsNone(estimate(np.sin(np.arange(rate*10)*2*np.pi*440/rate)))
        for target in [60,72,90,105,120,128,150,180,200,96]:
            x=np.zeros(rate*16)
            x[np.arange(.25*rate,len(x),60*rate/target).astype(int)]=.9
            self.assertEqual(estimate(x),target)
        path=app.root/'click.wav'
        app.audio.save(path,x)
        url,s=self.upload(path.read_bytes(),path.name)
        self.assertEqual(s['detectedBpm'],96)
        self.assertEqual(s['score']['bpm'],96)
        d=app.root/s['id']
        old=app.read(d)
        old.pop('detectedBpm')
        old['score']['bpm']=82
        old['revision']=1
        app.write(d,old)
        h={'X-Local':'1'}
        self.assertEqual(self.c.post(url+'/tempo',headers=h).status_code,202)
        app.pool.submit(lambda:None).result()
        updated=app.read(d)
        self.assertEqual(updated.pop('detectedBpm'),96)
        self.assertEqual(updated,old)
        self.assertEqual(self.c.post('/youtube',headers=h).status_code,404)
        with self.c.get('/') as homepage:
            self.assertNotIn(b'youtube',homepage.data.lower())

    def test_key_and_context(self):
        from backend.tonality import key_for,triad,PROFILES
        import numpy as np
        self.assertIsNone(key_for([],[],[]))
        for minor,root,name in [(0,4,'E major'),(1,9,'A minor'),(0,5,'F major')]:
            profile=np.roll(PROFILES[minor],root)
            events=[dict(p=i+60,t=i*20,d=round(w*3)) for i,w in enumerate(profile)]
            key=key_for(events,[],[])
            self.assertEqual(key['name'],name)
        chroma=np.zeros(12)
        chroma[[0,4,7,9]]=.25
        self.assertEqual(triad(chroma),'?')
        low=np.eye(12)[9]
        self.assertEqual(triad(chroma,key,low,low),'Am')
        chroma[0]=0
        self.assertEqual(triad(chroma,key,low,low),'?')
        score=app.audio.score([[],[]])
        score['keyEstimate']=key
        score['parts'][1]['notes']=[dict(t=0,d=4,p=70)]
        xml=musicxml(score)
        self.assertIn('<fifths>-1</fifths>',xml)
        self.assertIn('<step>B</step><alter>-1</alter>',xml)
