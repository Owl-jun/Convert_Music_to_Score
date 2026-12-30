import {chromium} from 'playwright'
import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {once} from 'node:events'

const server=process.argv.includes('--isolated') ? spawn('.venv/Scripts/python.exe',['-c',
  "import app;from werkzeug.serving import make_server;s=make_server('127.0.0.1',0,app.app,threaded=True);print(s.server_port,flush=True);s.serve_forever()"]) : null
let browser
try {
  const port=server?Number((await once(server.stdout,'data'))[0].toString().trim()):(process.argv.includes('--preview')?5081:5080)
  const base='http://127.0.0.1:'+port
  const path='/projects/432a5e2f-8116-4b83-944f-25af4ebf0d2a'
  browser=await chromium.launch({channel:'msedge'})
  const page=await browser.newPage({viewport:{width:1366,height:900}})
  const api=page.request
  const before=await (await api.get(base+path)).json()
  for(const mode of ['drums','lead','piano','bass','guitar']){
    const r=await api.get(base+path+'/score.pdf?mode='+mode,{timeout:100000})
    const data=await r.body()
    console.log(port,mode,r.status(),data.length)
    assert.equal(r.status(),200)
    assert.equal(r.headers()['content-type'],'application/pdf')
    assert.match(r.headers()['content-disposition'],/^attachment/)
    assert.equal(data.subarray(0,5).toString(),'%PDF-')
  }
  page.on('pageerror',e=>console.error(e))
  page.on('response',r=>{if(r.url().includes('score.pdf'))console.log('download response',r.status())})
  page.setDefaultTimeout(15000)
  await page.goto(base)
  await page.getByRole('button',{name:before.title,exact:true}).click()
  await page.getByRole('button',{name:'드럼',exact:true}).click()
  const pending=page.waitForEvent('download',{timeout:100000})
  pending.catch(()=>{})
  await page.locator('#pdf').click()
  await page.locator('#pdfStatus').filter({hasText:/다운로드 시작|오류|실패/}).waitFor({timeout:30000})
  assert.match(await page.locator('#pdfStatus').textContent(),/다운로드 시작/)
  const pdf=await pending
  assert.equal(pdf.suggestedFilename(),'drums.pdf')
  const chunks=[]
  for await(const chunk of await pdf.createReadStream())chunks.push(chunk)
  assert.equal(Buffer.concat(chunks).subarray(0,5).toString(),'%PDF-')
  assert.deepEqual(await (await api.get(base+path)).json(),before)
  console.log('Desktop download and state comparison passed')
} finally {
  await browser?.close()
  server?.kill()
}
