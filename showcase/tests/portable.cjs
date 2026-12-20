const {chromium}=require('playwright-core')
const {resolve,join}=require('path'),{pathToFileURL}=require('url')
const fs=require('fs'),assert=require('assert/strict'),os=require('os')
async function run(){
 const original=resolve(__dirname,'../../docs')
 const tmp=fs.mkdtempSync(join(os.tmpdir(),'ReWater-'))
 const file=join(tmp,'再生水方案 #1 (local).html')
 fs.copyFileSync(join(original,'index.html'),file,fs.constants.COPYFILE_EXCL)
 const b=await chromium.launch({channel:'msedge',headless:true})
 try{
 const p=await b.newPage({offline:true,acceptDownloads:true,reducedMotion:'no-preference'})
 const errors=[],url=pathToFileURL(file).href
 p.on('pageerror',e=>errors.push(e.message))
 p.on('request',r=>{if(r.url()!==url&&!/^(blob:|data:)/.test(r.url()))errors.push('external dependency')})
 await p.goto(url)
 assert.equal(await p.locator('html').getAttribute('lang'),'en')
 assert.equal(await p.locator('#cost').innerText(),'319.40')
 assert.deepEqual(fs.readdirSync(tmp),['再生水方案 #1 (local).html'])
 await p.locator('#zh').click()
 await p.locator('[data-level="20"]').click()
 assert.equal(await p.locator('#cost').innerText(),'296.25')
 await p.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true))
 for(const id of ['code','csv']){
  const [download]=await Promise.all([p.waitForEvent('download'),p.locator('#'+id).click()])
  assert(fs.readFileSync(await download.path()).equals(fs.readFileSync(join(original,download.suggestedFilename()))))
 }
 await p.reload()
 assert.equal(await p.locator('html').getAttribute('lang'),'en')
 assert.equal(await p.locator('#cost').innerText(),'319.40')
 assert.deepEqual(errors,[])
 console.log('Portable copy, offline first load, downloads and reload OK')
 } finally{
 await b.close()
 fs.unlinkSync(file)
 fs.rmdirSync(tmp)
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
