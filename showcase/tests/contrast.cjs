const {chromium}=require('playwright-core'),{resolve}=require('path'),{pathToFileURL}=require('url')
async function run(){
 const b=await chromium.launch({channel:'chrome',headless:true})
 try{
 const canvas=await b.newPage()
 for(let width of [1280,375])for(let language of ['en','zh']){
 const p=await b.newPage({viewport:{width,height:910},reducedMotion:'reduce'})
 await p.goto(pathToFileURL(resolve(__dirname,'../../docs/index.html')).href)
 await p.locator('#'+language).click()
 await p.evaluate(()=>{
 document.querySelectorAll('details').forEach(d=>d.open=true)
 document.querySelector('#inspect').click()
 document.querySelector('#pairLayer button').click()
 })
 await p.evaluate(()=>document.fonts.ready)
 const blocks=await p.evaluate(()=>{
 const texts=[],walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT)
 let n
 while(n=walker.nextNode()){
 if(!n.textContent.trim())continue
 const el=n.parentElement,svg=el instanceof SVGElement
 if(el.closest('.visuallyHidden,script,title,desc,style,option')||svg&&!['text','tspan'].includes(el.localName))continue
 const c=getComputedStyle(el),range=document.createRange()
 if(c.visibility!=='visible')continue
 range.selectNodeContents(n)
 for(const r of range.getClientRects()){
 if(r.width<1||r.height<1)continue
 const fg=svg?c.fill:c.color,colors=fg.match(/\d+/g)?.slice(0,3).map(Number)
 if(!colors)continue
 const size=parseFloat(c.fontSize)
 texts.push({description:n.textContent.slice(0,32),colors,required:size>=24||parseInt(c.fontWeight)>=700&&size>=18.67?3:4.5,rect:[r.x,r.y,r.width,r.height]})
 }
 }
 return texts
 })
 await p.addStyleTag({content:'*{-webkit-text-fill-color:transparent!important;text-shadow:none!important}svg text,svg tspan{fill:transparent!important;stroke:none!important}'})
 const screenshot=(await p.screenshot({fullPage:true,animations:'disabled'})).toString('base64')
 const failures=await canvas.evaluate(async({screenshot,blocks})=>{
 const img=new Image();img.src='data:image/png;base64,'+screenshot;await img.decode()
 const canvas=document.createElement('canvas');canvas.width=img.width;canvas.height=img.height
 const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(img,0,0)
 const lum=c=>c.slice(0,3).reduce((sum,v,i)=>{v/=255;return sum+[.2126,.7152,.0722][i]*(v<=.04045?v/12.92:((v+.055)/1.055)**2.4)},0)+.05
 const issues=[]
 for(const {description,rect,colors,required} of blocks){
 const [x,y,w,h]=rect
 const vals=[]
 for(let a of [.15,.3,.5,.7,.85])for(let b of [.35,.5,.65]){
 let bg=Array.from(ctx.getImageData(x+a*w,y+b*h,1,1).data)
 let ratio=lum(bg)/lum(colors);vals.push(Math.max(ratio,1/ratio))
 }
 vals.sort((a,b)=>a-b)
 if(vals[7]<required-.001)issues.push([description,colors,vals[7].toFixed(2),Math.round(y)])
 }
 return issues
 },{blocks,screenshot})
 if(failures.length)process.exitCode=1
 console.log(width,language,blocks.length,failures.length,JSON.stringify(failures.slice(0,6)))
 await p.close()
 }
 }finally{await b.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
