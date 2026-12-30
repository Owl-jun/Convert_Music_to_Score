import {chromium} from 'playwright'
import {writeFile} from 'node:fs/promises'
let content=''
process.stdin.setEncoding('utf8')
for await(const chunk of process.stdin)content+=chunk
const browser=await chromium.launch(process.platform==='win32'?{channel:'msedge'}:{})
try {
  const context=await browser.newContext({offline:true,javaScriptEnabled:false})
  const page=await context.newPage()
  await page.route('**/*',route=>route.abort())
  for(const file of JSON.parse(content)){
    await page.setContent(file.html)
    const bytes=await page.pdf({preferCSSPageSize:true})
    await writeFile(file.pdf,bytes,{flag:'wx'})
  }
}finally{await browser.close()}
