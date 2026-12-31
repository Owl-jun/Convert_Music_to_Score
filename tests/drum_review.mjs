import {chromium} from 'playwright'
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
const win=process.platform==='win32'
const server=spawn(win?'.venv/Scripts/python.exe':'.venv/bin/python',['-c',`
import app,sys,uuid,json,hashlib
sys.path.insert(0,'tests')
from test_drum_review import fixture
from werkzeug.serving import make_server
x,s=fixture()
from backend.drum_review import apply_to_new_score
apply_to_new_score(x,s)
from test_cymbals import sample
for i,p in enumerate((46,49,51)):
    y=sample(16000,1,p)
    x[32000*i:32000*i+len(y)]+=y
s['parts'][0]['notes'][1]['extra']=[]
app.root=app.root.parent/('review-browser-'+str(uuid.uuid4()))
d=app.root/str(uuid.uuid4())
d.mkdir(parents=True)
for name in ('mix','drums','0','1'): app.audio.save(d/(name+'.wav'),x)
(d/'separation.txt').touch()
(d/'cymbals-v1.json').write_text('[{"start":0.25,"pitch":46},{"start":2.25,"pitch":51}]')
lead=dict(s,mode='lead',parts=[dict(name='Lead',visible=True,notes=[])])
from test_bass_timing import fixture as bass_fixture
from backend import bass
raw,hits=bass_fixture()
import numpy as np
start=.65+200.4/7
raw.append(dict(start=start,end=start+8/7,pitch=40,periodicity=.98))
time=np.arange(32*16000)/16000-start
wave=(.15*np.sin(2*np.pi*82*time)+.04*np.sin(2*np.pi*328*time))*np.where(time<4/7,.4,1)
app.audio.save(d/'bass.wav',wave)
kit=[dict(sample=t+10400,pitch=p,strength=w) for t,p,w in hits]
data=json.dumps(dict(bass=raw,drums=kit,drumStartSample=10400,sampleRate=16000,bassEngine=bass.ENGINE,bassSource='test')).encode()
snapshot='performance-'+hashlib.sha256(data).hexdigest()+'.json'
(d/snapshot).write_bytes(data)
low=dict(s,mode='bass',bpm=105,offset=.65,bassEngine='performance',parts=[dict(name='Bass',visible=True,notes=bass.project(raw,105,.65))])
app.write(d,dict(title='Review',revision=1,status='ready',detectedBpm=120,score=lead,performanceFile=snapshot,variants=dict(lead=lead,drums=s,bass=low)))
server=make_server('127.0.0.1',0,app.app,threaded=True)
print(server.server_port,flush=True)
server.serve_forever()
`],{stdio:['ignore','pipe','inherit']})
let browser
try{
  const port=await new Promise((resolve,reject)=>{
    server.stdout.once('data',d=>resolve(Number(d.toString().trim())))
    server.once('exit',()=>reject(Error('Server exited')))
  })
  browser=await chromium.launch(win?{channel:'msedge'}:{})
  const page=await browser.newPage({viewport:{width:360,height:800}})
  page.setDefaultTimeout(6000)
  const click=name=>page.getByRole('button',{name,exact:true}).click()
  await page.goto('http://127.0.0.1:'+port)
  await click('Review')
  await click('드럼')
  await click('심벌 AI 대조')
  await page.getByText(/AI 일치/).waitFor()
  await page.getByText(/AI 불일치/).waitFor()
  await click('심벌 후보 찾기')
  await page.getByText(/16 kHz 분리음 · 심벌 후보 3개/).waitFor()
  await click('전체 선택·해제')
  await click('선택 적용')
  for(const [i,p] of ['46','49','51'].entries()){
    await page.locator('#events').selectOption(String(i))
    assert.equal(await page.locator('#p').inputValue(),'36')
    assert.equal(await page.locator('#extra').inputValue(),p)
  }
  await click('자동 교정 1개 검토·복원')
  await click('전체 선택·해제')
  await click('선택한 타격 복원')
  assert.equal(await page.locator('#p').inputValue(),'41')
  await click('실행 취소')
  assert.equal(await page.locator('#p').inputValue(),'36')
  await click('다시 실행')
  await click('교정 후보 찾기')
  await page.getByText(/교정 후보 1개/).waitFor()
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=360))
  await click('타격 듣기')
  await click('기준 듣기')
  await click('전체 선택·해제')
  await click('선택 적용')
  const pitch=()=>page.locator('#p').inputValue()
  assert.equal(await pitch(),'36')
  await click('실행 취소')
  assert.equal(await pitch(),'41')
  await click('다시 실행')
  await click('저장')
  await page.getByText('저장 완료',{exact:true}).waitFor()
  await page.reload()
  await click('Review')
  await click('드럼')
  assert.equal(await page.locator('#extra').inputValue(),'46')
  await page.locator('#events').selectOption('3')
  assert.equal(await pitch(),'36')
  assert.equal(await page.locator('#extra').inputValue(),'42')
  await click('이 음을 플로어 탐 기준으로')
  await click('교정 후보 찾기')
  await page.getByText(/직접 지정/).waitFor()
  await click('베이스')
  await page.locator('#events').selectOption('2')
  assert.equal(await page.locator('#t').inputValue(),'13')
  await click('드럼 기준 베이스 재정렬')
  await page.getByText(/드럼 기준점/).waitFor()
  assert.equal(await page.locator('#t').inputValue(),'12')
  await click('실행 취소')
  assert.equal(await page.locator('#t').inputValue(),'13')
  await click('다시 실행')
  await click('저장')
  await page.getByText('저장 완료',{exact:true}).waitFor()
  await page.reload()
  await click('Review')
  await click('베이스')
  await page.getByText(/드럼 기준점/).waitFor()
  await page.locator('#events').selectOption('2')
  assert.equal(await page.locator('#t').inputValue(),'12')
  await click('쉼표·연타 검토')
  await page.getByText(/연타 2개로 분리/).click()
  await click('선택한 베이스 수정 적용')
  assert.equal(await page.locator('#d').inputValue(),'4')
  await click('실행 취소')
  assert.equal(await page.locator('#d').inputValue(),'8')
  await click('같은 음 연타로 분리')
  assert.equal(await page.locator('#d').inputValue(),'4')
  await click('저장')
  await page.getByText('저장 완료',{exact:true}).waitFor()
  console.log('Review, compare, apply, undo, save, reopen and reference OK')
}finally{
  await browser?.close()
  server.kill()
}
