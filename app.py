from concurrent.futures import ThreadPoolExecutor
from threading import RLock
from pathlib import Path
import hashlib,json,shutil,uuid
import re
from flask import Flask,request,send_file,abort
from backend import audio,notation,sheets,tempo,stems,guitar,beat_origin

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

def analyze(d,experiment=None):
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
        origin=beat_origin.estimate(mix,bpm)
        if not stage('split'): return
        raw=[]
        for i,band in enumerate(audio.separate(mix)):
            if not stage('detect'+str(i)): return
            audio.save(d/f'{i}.wav',band)
            raw.append(audio.detect(band))
        (d/'raw.json').write_text(json.dumps(raw))
        extra={}
        if experiment and experiment[0]=='drumAI':
            from backend import drum_ai
            if not stage('drumAI'): return
            info,variant=drum_ai.run(d,experiment[1])
            validate(variant)
            notation.musicxml(variant)
            extra=dict(drumAI=info,variants=dict(drums=variant))
        elif experiment:
            from backend import keyboard
            if not stage('keyboard'): return
            info,variants=keyboard.run(d,*experiment)
            for variant in variants.values():
                validate(variant)
                notation.musicxml(variant)
            extra=dict(keyboard=info,variants=variants)
        offset=origin['offset'] if origin['autoApply'] and not experiment else 0
        score=dict(audio.score(raw,bpm or 120,offset=offset),offset=offset)
        stage('ready',score=score,detectedBpm=bpm,detectedStart=origin,**extra)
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

@app.post('/drumAI')
@app.post('/keyboard')
def keyboard_project():
    import wave
    f=request.files['file']
    source='drumAI' if request.path=='/drumAI' else request.form.get('source')
    bpm=request.form.get('bpm',type=int)
    if source not in (('drumAI',) if request.path=='/drumAI' else ('mix','stem')) or not bpm or not 30<=bpm<=240: abort(400)
    try:
        with wave.open(f.stream,'rb') as w:
            if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(44100,2,2): abort(415)
    except (wave.Error,EOFError): abort(415)
    f.stream.seek(0)
    return enqueue(f.filename,f.read(),(source,bpm))


def enqueue(filename,blob,experiment=None):
    key=hashlib.sha256(blob+audio.VERSION.encode()).hexdigest()
    with lock:
        for file in (() if experiment else root.glob('*/state.json')):
            d=file.parent
            s=read(d)
            if s['key']==key and s['status']=='ready':
                return dict(s,id=d.name,cached=True)
        d=root/str(uuid.uuid4())
        d.mkdir()
        (d/'input').write_bytes(blob)
        s=dict(title=Path(filename).stem[:50],status='queued',revision=0,key=key)
        if experiment and experiment[0]=='drumAI':
            s.update(key='drumAI-'+d.name,title='[드럼 AI 실험] '+s['title'])
        elif experiment:
            s.update(key='keyboard-'+d.name,title='[건반 실험 '+experiment[0]+'] '+s['title'])
        write(d,s)
        active.add(d.name)
        pool.submit(analyze,d,experiment)
        return dict(s,id=d.name),202

def measure_existing(d):
    try:
        mix=audio.decode(d/'mix.wav')
        bpm=tempo.estimate(mix)
        origin=beat_origin.estimate(mix,bpm)
        with lock:
            write(d,dict(read(d),detectedBpm=bpm,detectedStart=origin))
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

@app.get('/projects/<uuid:uid>/pulse')
def pulse(uid):
    d=root/str(uid)
    with lock:
        s=read(d)
        if s['status']!='ready' or d.name in active: abort(409)
        source='drums.wav' if (d/'drums.wav').is_file() else 'mix.wav'
        x=stems.read_wave(d/source)
        mix=stems.read_wave(d/'mix.wav')
        tracks={k:stems.read_wave(d/(k+'.wav')) for k in ('bass','other','drums','vocals') if (d/(k+'.wav')).is_file()}
    bpm=s.get('detectedBpm') or tempo.estimate(x)
    origin=beat_origin.estimate(mix,bpm,tracks)
    hits=sheets.drumtrack.raw_hits(x)
    candidates=tempo.alternatives(bpm,hits)
    for c in candidates:
        c['startOffset']=beat_origin.phase_origin(c['offset'],c['bpm'],origin['firstSignal'])
    return dict(source=source,candidates=candidates,origin=origin)


def generate(d,bpm,meter,offset,use_ai,key_id,extended,bass_engine='legacy'):
    def progress(stage,percent):
        with lock:
            write(d,dict(read(d),sheetProgress=f'{stage} {percent}%'))
    try:
        words=stems.prepare(d,progress) if use_ai else None
        guitar_output=guitar.prepare(d,progress) if use_ai else None
        progress('채보 및 정렬',0)
        performance={}
        result=sheets.build(d/'mix.wav',bpm,meter,offset,words,key_id,guitar_output,extended,
                            performance=performance,bass_engine=bass_engine)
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
    engine=q.get('bassEngine','performance' if use_ai else 'legacy')
    if engine not in ('legacy','performance') or (engine=='performance' and not use_ai): abort(400)
    if use_ai and not (stems.MODEL.is_file() and (stems.ASR/'model.bin').is_file() and guitar.WEIGHTS.is_file() and guitar.PITCH.is_file()):
        return {'error':'분리·가사 모델이 없습니다. scripts/install-ai.ps1을 실행하세요.'},400
    bpm,meter,offset=q.get('bpm'),q.get('meter'),q.get('offset')
    if not (type(bpm)==int and 30<=bpm<=240 and type(meter)==int and 2<=meter<=6 and
            type(offset) in (float,int) and 0<=offset<300): abort(400)
    with lock:
        s=read(d)
        if s['status']!='ready' or d.name in active or s['revision']!=q.get('revision'): abort(409)
        if s.get('keyboard') or s.get('drumAI'): abort(409)
        if s.get('variants') and engine=='performance':
            # Re-score a private copy. Never replace an existing edited score.
            src=d
            d=root/str(uuid.uuid4())
            d.mkdir()
            for name in ('input','mix.wav','0.wav','1.wav','raw.json','bass.wav',
                         'drums.wav','drums44.wav','vocals.wav','other.wav','separation.txt',
                         'words-v5.json','guitar.wav','basic-pitch-v1.npy'):
                if (src/name).is_file(): shutil.copyfile(src/name,d/name)
            s=dict(status='ready',score=s['score'],detectedBpm=s.get('detectedBpm'),
                   revision=0,key='bass-'+d.name,title=f'[Bass {bpm}] '+s['title'][:40])
        elif s.get('variants') and not q.get('replace'): abort(409)
        active.add(d.name)
        write(d,dict(s,sheetStatus='working',sheetProgress='작업 대기 중'))
        pool.submit(generate,d,bpm,meter,offset,use_ai,key_id,q.get('extended',True) is True,engine)
        return dict(id=d.name),202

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
            if s.get('drumAI') and mode=='drums': score['experimental']=True
            if s.get('keyboard') and mode in sheets.EXPERIMENTS:
                score.update(source=s['keyboard']['source'],review_required=True)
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
    check(mode is None or mode in (sheets.MODES|sheets.EXPERIMENTS))
    check(isinstance(s['parts'],list) and len(s['parts'])==(sheets.MODES|sheets.EXPERIMENTS).get(mode,2))
    beat=s.get('divisions',4)
    check(type(beat)==int and (beat==4 or (mode=='drums' and beat==8)))
    maximum=5000*beat//4
    number(s.get('length',1),1,maximum)
    for c in s.get('chords',[]):
        number(c['t'],0,5000)
        check(re.fullmatch(r'[A-G][#b]?(?:maj|min|dim|aug|sus|m|add)?[0-9]{0,2}(?:/[A-G][#b]?)?|[?]|N[.]C[.]',c['label']))
    for p in s['parts']:
        check(isinstance(p['name'],str) and 0<len(p['name'])<=20 and type(p['visible'])==bool)
        check(isinstance(p['notes'],list) and len(p['notes'])<=maximum)
        for n in p['notes']:
            if 'lyric' in n:
                check(mode=='lead' and isinstance(n['lyric'],str) and len(n['lyric'])<=48 and
                      all(ord(c)>=32 for c in n['lyric']))
            number(n['t'],0,maximum)
            number(n['d'],1,maximum-n['t'])
            if n['p'] is not None: number(n['p'],21,108)
            check(isinstance(n.get('extra',[]),list) and len(n.get('extra',[]))<=(len(sheets.KIT)-1 if mode=='drums' else 87 if mode in ('keysBP','keysMT') else 5))
            if mode=='drums' and n.get('extra'):
                check(n['p'] is not None and None not in n['extra'])
                check(len(set([n['p']]+n['extra']))==1+len(n['extra']))
            for pitch in [n['p']]+n.get('extra',[]):
                if pitch is not None:
                    number(pitch,21,108)
                    if mode=='drums': check(pitch in sheets.KIT)

cymbal_jobs=set()

def cache_cymbals(d):
    from backend import cymbals
    try:
        hits=cymbals.infer(stems.read_wave(d/'mix.wav'))
        tmp=d/'cymbals-v1.tmp'
        tmp.write_text(json.dumps(hits,allow_nan=False))
        tmp.replace(d/'cymbals-v1.json')
    except Exception:
        app.logger.exception('Local cymbal inference failed')
    finally:
        with lock:
            cymbal_jobs.discard(d.name)
            active.discard(d.name)

@app.get('/projects/<uuid:uid>/cymbal-status')
def cymbal_status(uid):
    d=root/str(uid)
    with lock:
        read(d)
        return dict(working=d.name in cymbal_jobs,ready=(d/'cymbals-v1.json').is_file())

@app.post('/projects/<uuid:uid>/drum-review')
def drum_review(uid):
    from backend.drum_review import suggest, LOW
    d=root/str(uid)
    q=request.get_json()
    if not isinstance(q,dict): abort(400)
    with lock:
        s=read(d)
        original=s.get('variants',{}).get('drums',{})
        if not original.get('separated') or not (d/'drums.wav').is_file(): abort(404)
        compare=q.get('kind')=='cymbalAI'
        if compare and d.name in cymbal_jobs: return dict(working=True),202
        if d.name in active or q.get('revision')!=s['revision']: abort(409)
        score=q.get('score')
        if not isinstance(score,dict) or score.get('mode')!='drums': abort(400)
        if any(score.get(k,v)!=original.get(k,v) for k,v in [('divisions',4),('offset',0),('bpm',0),('meter',0)]):
            return {'error':'박자나 템포 변경을 먼저 저장해 주세요.'},400
        refs=q.get('references',[])
        if not isinstance(refs,list) or len(refs)>12: abort(400)
        anchors={}
        for ref in refs:
            if (not isinstance(ref,dict) or type(ref.get('index'))!=int or
                type(ref.get('pitch'))!=int or ref['pitch'] not in LOW): abort(400)
            anchors[ref['index']]=ref['pitch']
        try:
            validate(score)
            notation.musicxml(score)
        except (ValueError,TypeError,KeyError,AttributeError):
            abort(400)
        cache=d/'cymbals-v1.json'
        if compare and not cache.is_file():
            if not all((Path('data/revision3/ymt')/f).is_file() for f in
                       ('encoder.onnx','decoder_step.onnx','ort_infer.py','vocab.json')):
                return {'error':'로컬 YourMT3+ 모델이 없습니다. 심벌 후보 찾기를 이용하세요.'},400
            active.add(d.name)
            cymbal_jobs.add(d.name)
            pool.submit(cache_cymbals,d)
            return dict(working=True),202
        if compare: model=json.loads(cache.read_bytes())
        cymbal_mode=compare or q.get('kind')=='cymbals'
        native=cymbal_mode and (d/'drums44.wav').is_file()
        x=stems.read_wave(d/('drums44.wav' if native else 'drums.wav'))
    if cymbal_mode:
        from backend import cymbals
        rate=44100 if native else 16000
        changes=cymbals.suggest(x,rate,score)
        if compare: changes=cymbals.compare(score,changes,model)
        return dict(changes=changes,rate=rate)
    try:
        return dict(changes=suggest(x,score,anchors))
    except ValueError:
        return {'error':'기준 타격의 저역 신호가 약하거나 동시타격입니다. 다른 음을 선택해 주세요.'},400

@app.post('/projects/<uuid:uid>/draft')
def draft(uid):
    body=request.get_json()
    if not isinstance(body,dict) or not isinstance(body.get('score'),dict): abort(400)
    score=body['score']
    with lock:
        state=read(root/str(uid))
        if state['status']!='ready' or state['revision']!=body.get('revision'): abort(409)
        mode=score.get('mode')
        if mode is not None and (not isinstance(mode,str) or mode not in state.get('variants',{})): abort(400)
        original=state['variants'][mode] if mode else state['score']
        if score.get('keyEstimate')!=original.get('keyEstimate'): abort(400)
    try:
        validate(score)
        return notation.render(score,state['title'],True),200,{'Cache-Control':'no-store'}
    except (TypeError,ValueError,KeyError,AttributeError):
        return {'error':'입력값과 음표 겹침을 확인하세요.'},400

@app.get('/projects/<uuid:uid>/<name>')
def asset(uid,name):
    d=root/str(uid)
    with lock:
        s=read(d)
        if s['status']!='ready': abort(409)
        if name in ('bass.json','bass-alignment.json','bass-review.json') and s.get('variants',{}).get('bass',{}).get('bassEngine')=='performance':
            snapshot=s.get('performanceFile','')
            if not re.fullmatch(r'performance-[0-9a-f]{64}\.json',snapshot): abort(404)
            perf=json.loads((d/snapshot).read_bytes())
            if name=='bass-review.json':
                from backend import bass_review
                score=s['variants']['bass']
                if not (d/'bass.wav').is_file(): abort(404)
                if score.get('bassAlignment',{})!=perf.get('bassAlignment',{}):
                    from backend import bass
                    origin=perf['drumStartSample']
                    attacks=[(h['sample']-origin,h['pitch'],h['strength']) for h in perf['drums']]
                    _,expected=bass.aligned_project(perf['bass'],score['bpm'],score['offset'],attacks)
                    if expected!=score.get('bassAlignment'): abort(409)
                changes=bass_review.suggest(stems.read_wave(d/'bass.wav'),perf['bass'],score)
                return dict(revision=s['revision'],changes=changes),200,{'Cache-Control':'no-store'}
            if name=='bass-alignment.json':
                from backend import bass
                score=s['variants']['bass']
                offset=score.get('offset',0)
                origin=perf.get('drumStartSample')
                if (perf.get('sampleRate')!=audio.RATE or origin!=round(offset*audio.RATE)
                        or not perf.get('drums') or score.get('bassAlignment')):
                    return {'error':'이 저장본은 재정렬할 수 없습니다.'},400
                raw=perf['bass']
                if score['parts'][0]['notes']!=bass.project(raw,score['bpm'],offset):
                    return {'error':'수정된 베이스 악보를 보호하기 위해 재정렬을 건너뛰었습니다.'},409
                attacks=[(h['sample']-origin,h['pitch'],h['strength']) for h in perf['drums']]
                notes,info=bass.aligned_project(raw,score['bpm'],offset,attacks)
                return dict(revision=s['revision'],notes=notes,alignment=info),200,{'Cache-Control':'no-store'}
            return {k:perf[k] for k in ('bass','bassEngine','bassSource','sampleRate')}
        if name=='drumAI.json' and s.get('drumAI'):
            return send_file(d/name,as_attachment=True)
        if name=='keyboard.json' and s.get('keyboard'):
            return send_file(d/name,as_attachment=True)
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
    try:
        data=notation.render(s['score'],s['title'])
    except Exception:
        app.logger.exception('PDF export failed for %s',uid)
        return {'error':'PDF 생성 실패 · Edge 또는 Node.js와 Playwright 설치 상태 및 서버 로그를 확인하세요.'},503
    filename=request.args.get('mode') or 'score'
    return data,200,{'Content-Type':'application/pdf','Cache-Control':'no-store',
                     'Content-Disposition':f'attachment; filename="{filename}.pdf"'}

if __name__=='__main__':
    for f in root.glob('*/state.json'):
        s=read(f.parent)
        if s.get('sheetStatus')=='working':
            write(f.parent,dict(s,sheetStatus='failed',sheetError='서버 중단'))
        if s['status'] not in ('ready','failed','cancelled'):
            write(f.parent,dict(s,status='failed',error='서버 중단'))
    app.run(host='127.0.0.1',port=5080)


