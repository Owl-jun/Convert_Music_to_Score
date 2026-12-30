import {chromium} from 'playwright'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
const server=spawn('.venv/Scripts/python.exe',['-c',`import app
from werkzeug.serving import make_server
app.root=app.root.parent/('drums43-'+str(app.uuid.uuid4()))
app.root.mkdir()
s=make_server('127.0.0.1',0,app.app,threaded=True)
print(s.server_port,app.root.name,flush=True)
s.serve_forever()`])
server.stderr.resume()
let browser
try{
  const [port,folder]=(await once(server.stdout,'data'))[0].toString().trim().split(' ')
  console.log(port,folder)
  const base='http://127.0.0.1:'+port
  browser=await chromium.launch({channel:'msedge'})
  const page=await browser.newPage()
  page.on('pageerror',console.error)
  await page.goto(base)
  await page.locator('summary').filter({hasText:'드럼 AI'}).click()
  await page.locator('#drumAI input[type=file]').setInputFiles('data/live/band.wav')
  await page.locator('#drumAI input[name=bpm]').fill('155')
  const post=page.waitForResponse(r=>r.url()===base+'/drumAI')
  await page.locator('#drumAI button').click()
  const url=base+'/projects/'+(await (await post).json()).id
  await page.locator('#description').filter({hasText:'YourMT3+'}).waitFor({timeout:180000})
  const raw=async()=>await (await page.request.get(url+'/drumAI.json')).body()
  const before=await raw()
  const {info,model}=JSON.parse(before)
  console.log(info)
  assert.equal(model.length,189)
  assert.equal(info.matched,108)
  await page.frameLocator('#preview').locator('svg').first().waitFor()
  await page.locator('#name').fill('Kit review')
  await page.locator('#name').press('Tab')
  await page.getByRole('button',{name:'저장',exact:true}).click()
  await page.getByText('저장 완료',{exact:true}).waitFor()
  const dl=page.waitForEvent('download')
  await page.locator('#pdf').click()
  const pdf=await dl
  await pdf.saveAs('data/'+folder+'/review.pdf')
  assert.equal(await pdf.failure(),null)
  assert.deepEqual(before,await raw())
  assert.equal((await (await page.request.get(url)).json()).variants.drums.parts[0].name,'Kit review')
}finally{await browser?.close();server.kill()}
