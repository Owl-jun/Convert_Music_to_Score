import {chromium} from 'playwright'
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
const win=process.platform==='win32'
const server=spawn(win?'.venv/Scripts/python.exe':'.venv/bin/python',['-c',`
import app,sys,uuid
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
app.write(d,dict(title='Review',revision=1,status='ready',detectedBpm=120,score=lead,variants=dict(lead=lead,drums=s)))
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
  console.log('Review, compare, apply, undo, save, reopen and reference OK')
}finally{
  await browser?.close()
  server.kill()
}
