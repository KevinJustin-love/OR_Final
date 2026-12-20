const {chromium}=require('playwright-core'),{resolve}=require('path'),{pathToFileURL}=require('url'),fs=require('fs');
const {AxeBuilder}=require('@axe-core/playwright');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 for(const [width,lang] of [[1366,'en'],[390,'zh'],[390,'en'],[1366,'zh']]){
  const ctx=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
  const page=await ctx.newPage();
  await page.goto(pathToFileURL(resolve(__dirname,'../../docs/index.html')).href);
  await page.locator('#'+lang).click();
  await page.evaluate(()=>{
   document.querySelectorAll('details').forEach(d=>d.open=true);
   document.querySelector('#inspect').click();
   document.querySelector('[data-filter=JP]').click();
  });
  await page.evaluate(()=>document.fonts.ready);
  const report=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']).analyze();
  const bad=report.violations.map(v=>({id:v.id,count:v.nodes.length,targets:v.nodes.slice(0,3).map(x=>[x.target,x.failureSummary])}));
  if(bad.length)process.exitCode=1;
  if(process.env.REWATER_REPORT)fs.writeFileSync(width+'-'+lang+'-axe.json',JSON.stringify({violations:bad,incomplete:report.incomplete.map(v=>[v.id,v.nodes.length]),passed:report.passes.map(v=>v.id)},null,2));
  console.log(width,lang,report.passes.length,JSON.stringify(bad).slice(0,1800));
  await ctx.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
