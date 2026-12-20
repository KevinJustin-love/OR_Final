const {chromium}=require('playwright-core'),{resolve}=require('path'),{pathToFileURL}=require('url'),fs=require('fs'),assert=require('assert/strict')
const root=resolve(__dirname,'../../docs')
async function test(engine,width){
const b=await chromium.launch({channel:engine,headless:true,args:['--disable-background-networking']})
try{
const errors=[],p=await b.newPage({viewport:{width,height:862},reducedMotion:'reduce',acceptDownloads:true})
p.setDefaultTimeout(4000)
p.on('pageerror',e=>errors.push(e.message))
p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,180))})
p.on('request',r=>{if(!/^(file|blob|data):/.test(r.url()))errors.push(r.url().slice(0,100))})
await p.goto(pathToFileURL(resolve(root,'index.html')).href)
await p.evaluate(()=>document.fonts.ready)
await p.context().setOffline(true)
const l=s=>p.locator(s),click=s=>l(s).click(),val=s=>l(s).inputValue(),txt=s=>l(s).innerText(),check=async(s,v)=>assert.equal(await txt(s),v,s)
const range=(s,v)=>l(s).evaluate((e,v)=>{e.value=v;e.dispatchEvent(new Event('input'))},v)
const data=await p.evaluate(()=>{const {demo,risk}=JSON.parse(document.querySelector('#evidence').textContent);return {demo,risk}})
assert.equal(await l('html').getAttribute('lang'),'en')
assert(await l('body.stopped').count())
await click('#motion');assert(!await l('body.stopped').count());await click('#motion')
if(width<500){
await l('#menu').focus();await p.keyboard.press('Enter');assert(await l('#links.open').count());assert.equal(await p.evaluate(()=>document.activeElement.hash),'#demo');await p.keyboard.press('Escape');assert(!await l('#links.open').count())
await click('#menu');await click('#links a[href="#demo"]')
}
await check('#cost','319.40')
await click('[data-level="20"]');await check('#cost','296.25')
await click('#inspect');assert(await l('#details').isVisible())
for(const i of [2,0,1]){const s='[data-scene="'+i+'"]';await click(s);assert.equal(await l(s).getAttribute('aria-pressed'),'true')}
for(let i=0;i<=30;i++){await range('#share',i);await check('#cost',data.demo.levels[i].total.toFixed(2))}
await click('#costPlot');assert(+await val('#share')<20)
await click('#tuning summary');await range('#capacity',57);await range('#risk',7.5);await range('#share',9.3)
await l('#share').press('ArrowRight');assert.equal(await val('#share'),'9.4')
const cost=await txt('#cost')
await click('#model summary')
await check('#feeCoef','7.5');await check('#storeCoef','57');await check('#pipeCoef','9.4%')
assert.equal(await l('#shiftInputs tr').count(),3)
await click('#model summary')
await click('#zh');await check('#cost',cost);assert.equal(await val('#risk'),'7.5')
async function download(s){
const [d]=await Promise.all([p.waitForEvent('download'),click(s)])
const bytes=fs.readFileSync(await d.path())
if(s==='#savePlan'){const plan=JSON.parse(bytes.toString());assert.equal(plan.solution.total.toFixed(2),cost)}
else assert(bytes.equals(fs.readFileSync(resolve(root,d.suggestedFilename()))))
}
await download('#savePlan');await click('#reset');await check('#cost','319.40')
for(let mask=0,prev=0;mask<8;prev=mask++){
for(let i=0;i<3;i++)if((prev^mask)&(1<<i))await click('#fix'+i)
for(let key of ['value','total'])assert((await txt('#riskValues')).includes(data.risk[mask][key].toFixed(4)))
}
await click('#restore');await click('#fixAll');await click('#restore')
for(let [f,counts] of Object.entries({JD:[4,4,6],JT:[4,4,6],JP:[4,4,5],all:[12,12,17]})){
await click('[data-filter="'+f+'"]')
assert.deepEqual(await l('#bars .segments').evaluateAll(a=>a.map(e=>e.querySelectorAll('.yes').length)),counts)
if(await l('#pairLayer').isVisible()){
await l('#pairLayer button').first().click();await p.keyboard.press('End');assert.equal(await val('#pickPair'),String((await l('#pairLayer button').count())-1))
await p.keyboard.press('Escape');assert(!await l('#trialPanel').isVisible())
}
}
if(await l('#pickPair').isVisible())await l('#pickPair').selectOption('5');else await l('#pairLayer button').nth(5).click();await click('#en');assert.equal(await val('#pickPair'),'5')
await click('#closeTrial')
const state=()=>p.evaluate(()=>Array.from(document.querySelectorAll('details'),d=>d.open))
const beforePrint=await state()
const pdf=await p.pdf({format:'A4',printBackground:true})
assert(pdf.length>20000)
assert.deepEqual(await state(),beforePrint)

await p.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true))
for(let [series,counts] of Object.entries({all:['77,129','1,993'],open:['36,546','491'],limited:['40,583','1,502']})){
 await click('[data-series="'+series+'"]')
 assert.deepEqual((await l('#cgRows td').allTextContents()).slice(0,2),counts)
}
assert.deepEqual(await l('#faultRows td').allTextContents(),['1,021','0','1,021','0','0','0'])
for(let i=0;i<=100;i++){
 await range('#mix',i)
 assert.equal(await txt('#mixGap'),Math.abs(14*i/100-7).toFixed(3))
 assert.equal(await l('#mixVerdict.pass').count(),i===0||i===100?1:0)
}
await click('[data-mix="0"]');await check('#priceOne','21.500');await check('#priceTwo','14.500')
await click('[data-mix="100"]');await check('#priceOne','17.000');await check('#priceTwo','24.000')
await click('[data-mix="50"]');await check('#mixGap','0.000')
for(let s of ['#code','#csv'])await download(s)
for(let lang of ['zh','en']){
await click('#'+lang)
for(let w of [320,360,375,390,411,560,600,719,768,900,901,950,1024,1200,1440,1920]){
await p.setViewportSize({width:w,height:850})
const bad=await p.evaluate(()=>[document.documentElement.scrollWidth,...Array.from(document.querySelectorAll('button,h1,h2,h3,p,summary')).filter(e=>e.clientWidth>1&&e.scrollWidth>e.clientWidth+3).map(e=>e.innerText.slice(0,40))])
if(bad[0]>w||bad.length>1)errors.push([lang,w,bad])
}
}
assert.deepEqual(errors,[])
console.log(engine,width,b.version(),'OK')
}finally{await b.close()}}
(async()=>{for(const e of ['chrome','msedge'])for(const w of [1366,375])await test(e,w)})().catch(e=>{console.error(e);process.exitCode=1})
