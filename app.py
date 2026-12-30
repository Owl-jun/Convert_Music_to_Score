from concurrent.futures import ThreadPoolExecutor
from threading import RLock
from pathlib import Path
import hashlib,json,shutil,uuid
import re
from flask import Flask,request,send_file,abort
from backend import audio,notation,sheets,tempo,stems,guitar

app=Flask(__name__,static_folder='frontend')
app.config.update(MAX_CONTENT_LENGTH=100*1024**2,TRUSTED_HOSTS=['localhost','127.0.0.1'])
root=Path(__file__).parent.resolve()/'data'/'projects'
root.mkdir(exist_ok=True,parents=True)
pool=ThreadPoolExecutor(1)
lock=RLock()
active=set()

def read(d):
    if not (d/'state.json').is_file(): abort(404)
    return json.loads((d/'state.json').read_text())

def write(d,state):
    tmp=d/'state.tmp'
    tmp.write_text(json.dumps(state))
    tmp.replace(d/'state.json')

def analyze(d):
    def stage(status,**kw):
        with lock:
            s=read(d)
            if s['status']=='cancelled': return False
            write(d,dict(s,status=status,**kw))
            return True
    try:
        if not stage('decode'): return
        mix=audio.decode(d/'input')
        audio.save(d/'mix.wav',mix)
        if not stage('tempo'): return
        bpm=tempo.estimate(mix)
        if not stage('split'): return
        raw=[]
        for i,band in enumerate(audio.separate(mix)):
            if not stage('detect'+str(i)): return
            audio.save(d/f'{i}.wav',band)
            raw.append(audio.detect(band))
        (d/'raw.json').write_text(json.dumps(raw))
        stage('ready',score=audio.score(raw,bpm or 120),detectedBpm=bpm)
    except Exception as exc:
        stage('failed',error=str(exc) or type(exc).__name__)
    finally:
        with lock: active.discard(d.name)

@app.before_request
def guard():
    if request.method!='GET' and request.headers.get('X-Local')!='1': abort(403)

@app.get('/')
def home(): return app.send_static_file('index.html')

formats=('.mp4','.wav','.mp3','.flac')

@app.route('/projects',methods=['GET','POST'])
def projects():
    if request.method=='GET':
        with lock:
            return [dict(id=f.parent.name,title=read(f.parent)['title']) for f in root.glob('*/state.json')]
    f=request.files['file']
    if Path(f.filename).suffix.lower() not in formats: abort(415)
    return enqueue(f.filename,f.read())

def enqueue(filename,blob):
    key=hashlib.sha256(blob+audio.VERSION.encode()).hexdigest()
    with lock:
        for file in root.glob('*/state.json'):
            d=file.parent
            s=read(d)
            if s['key']==key and s['status']=='ready':
                return dict(s,id=d.name,cached=True)
        d=root/str(uuid.uuid4())
        d.mkdir()
        (d/'input').write_bytes(blob)
        s=dict(title=Path(filename).stem[:50],status='queued',revision=0,key=key)
        write(d,s)
        active.add(d.name)
        pool.submit(analyze,d)
        return dict(s,id=d.name),202

def measure_existing(d):
    try:
        bpm=tempo.estimate(audio.decode(d/'mix.wav'))
        with lock:
            write(d,dict(read(d),detectedBpm=bpm))
    except Exception:
        app.logger.exception('Tempo estimation failed')
        with lock:
            write(d,dict(read(d),detectedBpm=None))
    finally:
        with lock: active.discard(d.name)

@app.post('/projects/<uuid:uid>/tempo')
def measure_tempo(uid):
    d=root/str(uid)
    with lock:
        s=read(d)
        if s['status']!='ready': abort(409)
        if 'detectedBpm' in s: return dict(bpm=s['detectedBpm'])
        if d.name not in active:
            active.add(d.name)
            pool.submit(measure_existing,d)
        return {},202

def generate(d,bpm,meter,offset,use_ai,key_id,extended):
    def progress(stage,percent):
        with lock:
            write(d,dict(read(d),sheetProgress=f'{stage} {percent}%'))
    try:
        words=stems.prepare(d,progress) if use_ai else None
        guitar_output=guitar.prepare(d,progress) if use_ai else None
        progress('채보 및 정렬',0)
        performance={}
        result=sheets.build(d/'mix.wav',bpm,meter,offset,words,key_id,guitar_output,extended,
                            performance=performance)
        for score in result.values():
            validate(score)
            notation.musicxml(score)
        with lock:
            s=read(d)
            payload=json.dumps(performance,allow_nan=False,sort_keys=True).encode()
            snapshot='performance-'+hashlib.sha256(payload).hexdigest()+'.json'
            target=d/snapshot
            if not target.exists():
                with target.open('xb') as f:
                    f.write(payload)
            elif target.read_bytes()!=payload:
                raise ValueError('Performance snapshot mismatch')
            write(d,dict(s,variants=result,performanceFile=snapshot,sheetStatus='ready',
                         sheetProgress='',revision=s['revision']+1))
    except Exception as exc:
        with lock:
            write(d,dict(read(d),sheetStatus='failed',sheetError=str(exc)))
    finally:
        with lock: active.discard(d.name)

@app.post('/projects/<uuid:uid>/sheets')
def create_sheets(uid):
    d=root/str(uid)
    q=request.get_json()
    key_id=q.get('keyId')
    if key_id is not None and (type(key_id)!=int or not 0<=key_id<24): abort(400)
    use_ai=q.get('useAI',False) is True
    if use_ai and not (stems.MODEL.is_file() and (stems.ASR/'model.bin').is_file() and guitar.WEIGHTS.is_file() and guitar.PITCH.is_file()):
        return {'error':'분리·가사 모델이 없습니다. scripts/install-ai.ps1을 실행하세요.'},400
    bpm,meter,offset=q.get('bpm'),q.get('meter'),q.get('offset')
    if not (type(bpm)==int and 30<=bpm<=240 and type(meter)==int and 2<=meter<=6 and
            type(offset) in (float,int) and 0<=offset<300): abort(400)
    with lock:
        s=read(d)
        if s['status']!='ready' or d.name in active or s['revision']!=q.get('revision'): abort(409)
        if s.get('variants') and not q.get('replace'): abort(409)
        active.add(d.name)
        write(d,dict(s,sheetStatus='working',sheetProgress='작업 대기 중'))
        pool.submit(generate,d,bpm,meter,offset,use_ai,key_id,q.get('extended',True) is True)
        return {},202

@app.route('/projects/<uuid:uid>',methods=['GET','DELETE','PATCH','POST'])
def project(uid):
    d=root/str(uid)
    with lock:
        s=read(d)
        if request.method=='DELETE':
            if d.name in active: abort(409)
            shutil.rmtree(d)
            return {}
        if request.method=='POST':
            if d.name in active and s['status'] not in ('ready','failed'):
                s['status']='cancelled'
                write(d,s)
        if request.method=='PATCH':
            body=request.get_json()
            if s['status']!='ready' or s['revision']!=body.get('revision') or d.name in active: abort(409)
            score=body['score']
            if not isinstance(score,dict): abort(400)
            mode=score.get('mode')
            if mode is not None and (not isinstance(mode,str) or mode not in s.get('variants',{})): abort(400)
            if score.get('keyEstimate')!=s.get('variants',{}).get(mode,{}).get('keyEstimate'): abort(400)
            try:
                validate(score)
                notation.musicxml(score)
            except (ValueError,TypeError,KeyError,AttributeError):
                return {'error':'범위, 파트 선택 또는 음표 겹침 확인'},400
            if score.get('mode'):
                if score['mode'] not in s.get('variants',{}): abort(400)
                s['variants'][score['mode']]=score
            else: s['score']=score
            s['revision']+=1
            write(d,s)
        return dict(s,id=d.name)

def validate(s):
    def check(v):
        if not v: raise ValueError()
    def number(v,a,b): check(type(v)==int and a<=v<=b)
    number(s['bpm'],30,240)
    number(s['meter'],2,6)
    mode=s.get('mode')
    check(mode is None or mode in sheets.MODES)
    check(isinstance(s['parts'],list) and len(s['parts'])==sheets.MODES.get(mode,2))
    number(s.get('length',1),1,5000)
    for c in s.get('chords',[]):
        number(c['t'],0,5000)
        check(re.fullmatch(r'[A-G][#b]?(?:maj|min|dim|aug|sus|m|add)?[0-9]{0,2}(?:/[A-G][#b]?)?|[?]|N[.]C[.]',c['label']))
    for p in s['parts']:
        check(isinstance(p['name'],str) and 0<len(p['name'])<=20 and type(p['visible'])==bool)
        check(isinstance(p['notes'],list) and len(p['notes'])<=5000)
        for n in p['notes']:
            if 'lyric' in n:
                check(mode=='lead' and isinstance(n['lyric'],str) and len(n['lyric'])<=48 and
                      all(ord(c)>=32 for c in n['lyric']))
            number(n['t'],0,5000)
            number(n['d'],1,5000-n['t'])
            if n['p'] is not None: number(n['p'],21,108)
            check(isinstance(n.get('extra',[]),list) and len(n.get('extra',[]))<=5)
            for pitch in [n['p']]+n.get('extra',[]):
                if pitch is not None:
                    number(pitch,21,108)
                    if mode=='drums': check(pitch in sheets.DRUMS)

@app.get('/projects/<uuid:uid>/<name>')
def asset(uid,name):
    d=root/str(uid)
    with lock:
        s=read(d)
        if s['status']!='ready': abort(409)
        if name in ['0.wav','1.wav','mix.wav']: return send_file(d/name)
        if name in [n+'.wav' for n in (*stems.NAMES,'guitar')] and (d/'separation.txt').exists() and (d/name).is_file():
            return send_file(d/name)
        if name not in ('score.pdf','preview'): abort(404)
        if request.args.get('mode'):
            mode=request.args['mode']
            if mode not in s.get('variants',{}): abort(404)
            s['score']=s['variants'][mode]
            s['title']=s['title'][:19]+' / '+mode.title()
    if name=='preview': return notation.render(s['score'],s['title'],True),200,{'Cache-Control':'no-store'}
    return notation.render(s['score'],s['title']),200,{'Content-Type':'application/pdf','Cache-Control':'no-store'}

if __name__=='__main__':
    for f in root.glob('*/state.json'):
        s=read(f.parent)
        if s.get('sheetStatus')=='working':
            write(f.parent,dict(s,sheetStatus='failed',sheetError='서버 중단'))
        if s['status'] not in ('ready','failed','cancelled'):
            write(f.parent,dict(s,status='failed',error='서버 중단'))
    app.run(host='127.0.0.1',port=5080)


