import {chromium} from 'playwright'
let html=''
process.stdin.setEncoding('utf8')
for await (const chunk of process.stdin) html+=chunk
const browser=await chromium.launch(process.platform==='win32'?{channel:'msedge'}:{})
try {
  const page=await browser.newPage()
  await page.setContent(html)
  process.stdout.write(await page.pdf({preferCSSPageSize:true}))
} finally {await browser.close()}
