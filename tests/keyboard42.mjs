import {chromium} from 'playwright'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'

const server=spawn('.venv/Scripts/python.exe',['-c',`import app, numpy as np, wave
from werkzeug.serving import make_server
app.root=app.root.parent/('keys42-'+str(app.uuid.uuid4()))
app.root.mkdir()
t=np.arange(44100*6)/44100
x=sum(.14*np.sin(2*np.pi*f*t) for f in (220,330,440))*np.exp(-3*(t%1))
with wave.open(str(app.root/'tones.wav'),'wb') as w:
 w.setparams((2,2,44100,0,'NONE',''))
 w.writeframes(np.repeat((x*32767).astype('<i2'),2).tobytes())
s=make_server('127.0.0.1',0,app.app,threaded=True)
print(s.server_port,app.root.name,flush=True)
s.serve_forever()`])
server.stderr.on('data',b=>{if(!b.toString().includes('HTTP/'))console.error(b.toString())})
let browser
try{
  const [port,folder]=(await once(server.stdout,'data'))[0].toString().trim().split(' ')
  const base='http://127.0.0.1:'+port
  console.log(port,folder)
  browser=await chromium.launch({channel:'msedge'})
  const page=await browser.newPage()
  page.on('pageerror',console.error)
  page.setDefaultTimeout(15000)
  await page.goto(base)
  await page.locator('summary').filter({hasText:'건반'}).click()
  for(const [file,source] of [['data/live/piano.wav','stem'],['data/live/band.wav','mix'],['data/'+folder+'/tones.wav','stem']]){
    await page.locator('#keyboard input[type=file]').setInputFiles(file)
    await page.locator('#keyboard select').selectOption(source)
    await page.locator('#keyboard input[type=number]').fill(file.endsWith('tones.wav')?'120':'155')
    const created=page.waitForResponse(r=>r.url()===base+'/keyboard')
    await page.locator('#keyboard button').click()
    const id=(await (await created).json()).id
    const url=base+'/projects/'+id
    for(let i=0;i<180;i++){
      const state=await (await page.request.get(url)).json()
      if(state.status==='failed')throw Error(state.error)
      if(state.status==='ready'){console.log(file,state.keyboard);break}
      await page.waitForTimeout(1000)
    }
    const raw=async()=>await (await page.request.get(url+'/keyboard.json')).body()
    const before=await raw()
    await page.locator('#variants button').first().waitFor()
    for(const engine of ['Basic Pitch','YourMT3+']){
      await page.locator('#variants button').filter({hasText:engine}).click()
      await page.frameLocator('#preview').locator('svg').first().waitFor()
      if(await page.locator('#events option').count()){
        const pitch=page.locator('#p')
        const old=Number(await pitch.inputValue())
        await pitch.fill(String(old===108?107:old+1))
        await pitch.press('Tab')
      }
      await page.locator('#name').fill('Edited keys')
      await page.locator('#name').press('Tab')
      await page.getByRole('button',{name:'저장',exact:true}).click()
      await page.getByText('저장 완료',{exact:true}).waitFor()
      const pending=page.waitForEvent('download')
      await page.locator('#pdf').click()
      const chunks=[]
      for await(const chunk of await (await pending).createReadStream())chunks.push(chunk)
      assert.equal(Buffer.concat(chunks).subarray(0,5).toString(),'%PDF-')
    }
    assert.deepEqual(before,await raw())
    const state=await (await page.request.get(url)).json()
    assert.equal(state.revision,2)
    assert.ok(Object.values(state.variants).every(v=>v.parts[0].name==='Edited keys'))
    console.log('edits, both PDFs and raw preservation passed')
  }
}finally{await browser?.close();server.kill()}
