// Isolated integration check using the authorized local staging copy.
import {chromium} from 'playwright'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
const server=spawn('.venv/Scripts/python.exe',['-c',`import app,shutil,json
from werkzeug.serving import make_server
app.root=app.root.parent/('bass44-'+str(app.uuid.uuid4()))
d=app.root/str(app.uuid.uuid4())
shutil.copytree('data/r44-source',d)
raw=json.loads((d/'raw.json').read_bytes())
app.write(d,dict(title='Bass baseline',status='ready',revision=0,detectedBpm=75,key=d.name,score=app.audio.score(raw,75)))
app.generate(d,75,4,0,True,None,True)
s=app.read(d)
assert s['sheetStatus']=='ready',s.get('sheetError')
assert len(s['variants']['bass']['parts'][0]['notes'])==298
server=make_server('127.0.0.1',0,app.app,threaded=True)
print(server.server_port,app.root.name,d.name,flush=True)
server.serve_forever()`])
server.stderr.on('data',b=>{if(!b.toString().includes('HTTP/'))console.error(b.toString().slice(-500))})
let browser
try{
  const [port,folder,id]=(await once(server.stdout,'data'))[0].toString().trim().split(' ')
  console.log(port,folder,id)
  const base='http://127.0.0.1:'+port
  const original='data/'+folder+'/'+id+'/'
  const before=await readFile(original+'state.json')
  const snapshot=original+JSON.parse(before).performanceFile
  const initial=await readFile(snapshot)
  browser=await chromium.launch({channel:'msedge'})
  const page=await browser.newPage()
  page.on('pageerror',console.error)
  await page.goto(base)
  await page.getByRole('button',{name:'Bass baseline'}).click()
  await page.locator('#pulse').click()
  await page.locator('#pulseResult button').filter({hasText:'백비트 후보 · 150 BPM'}).click()
  assert.equal(await page.locator('#tempo').inputValue(),'150')
  await page.locator('#bassEngine').selectOption('performance')
  const response=page.waitForResponse(r=>r.url().endsWith('/sheets'))
  await page.locator('#generate').click()
  const res=await response
  assert.equal(res.status(),202)
  const next=(await res.json()).id
  assert.notEqual(next,id)
  const url=base+'/projects/'+next
  for(let i=0;i<120;i++){
    const s=await (await page.request.get(url)).json()
    if(s.sheetStatus==='failed')throw Error(s.sheetError)
    if(s.sheetStatus==='ready')break
    await page.waitForTimeout(1000)
  }
  const state=await (await page.request.get(url)).json()
  const score=state.variants.bass
  const notes=score.parts[0].notes
  assert.equal(score.bassEngine,'performance')
  assert.equal(score.bpm,150)
  const raw=async()=>await (await page.request.get(url+'/bass.json')).body()
  const data=await raw()
  const attacks=JSON.parse(data).bass
  assert.ok(attacks.every((n,i)=>n.end>n.start&&(!i||n.start>=attacks[i-1].end)))
  console.log('score',notes.length,'raw',JSON.parse(data).bass.length,'offset',score.offset)
  assert.ok(notes.slice(0,6).every((n,i)=>n.p===notes[0].p&&n.d===2&&n.t===notes[0].t+2*i))
  for(const [label,mode] of [['베이스','bass'],['멜로디 + 코드','lead']]){
    await page.getByRole('button',{name:label,exact:true}).click()
    await page.frameLocator('#preview').locator('svg').first().waitFor()
    const pending=page.waitForEvent('download',{timeout:100000})
    await page.locator('#pdf').click()
    const download=await pending
    await download.saveAs('data/'+folder+'/'+mode+'.pdf')
    assert.equal(await download.failure(),null)
  }
  await page.getByRole('button',{name:'베이스',exact:true}).click()
  const originalPitch=await page.locator('#p').inputValue()
  await page.locator('#p').fill(String(Number(originalPitch)+1))
  await page.locator('#p').press('Tab')
  await page.getByRole('button',{name:'저장',exact:true}).click()
  await page.getByText('저장 완료',{exact:true}).waitFor()
  assert.deepEqual(data,await raw())
  const edited=await (await page.request.get(url)).json()
  assert.equal(edited.variants.bass.parts[0].notes[0].p,Number(originalPitch)+1)
  assert.deepEqual(before,await readFile(original+'state.json'))
  assert.deepEqual(initial,await readFile(snapshot))
  console.log('PDF, edit, raw preservation, source state and snapshot passed')
}finally{await browser?.close();server.kill()}
