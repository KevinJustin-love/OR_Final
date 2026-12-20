const {chromium}=require('playwright-core'),{resolve}=require('path'),{pathToFileURL}=require('url'),fs=require('fs')
async function run(){
 const b=await chromium.launch({channel:'msedge',headless:true,args:['--disable-background-networking']})
 const start=Date.now()
 try{
 const p=await b.newPage({viewport:{width:1024,height:900},reducedMotion:'reduce'})
 const errors=[]
 p.on('pageerror',e=>errors.push(e.message))
 p.on('request',r=>{if(!/^(file:|blob:|data:)/.test(r.url()))errors.push('unexpected request')})
 await p.goto(pathToFileURL(resolve(__dirname,'../../docs/index.html')).href)
 await p.locator('#inspect').click()
 await p.locator('#tuning summary').click()
 let count=0
 for(let cap=0;cap<=80;cap++){
 const n=await p.evaluate(cap=>{
 const $=id=>document.getElementById(id),many=sel=>Array.from(document.querySelectorAll(sel)), num=e=>Number(e.textContent)
 const set=(id,x)=>{$(id).value=x;$(id).dispatchEvent(new Event('input'))}
 const d=JSON.parse($('evidence').textContent).demo.input
 set('capacity',cap)
 let n=0
 for(let r=1;r<=16;r++){
 const scene=(cap+r)%3
 document.querySelector('[data-scene="'+scene+'"]').click()
 set('risk',r/2)
 const {demand,available}=d.scenarios[scene]
 let prev=Infinity
 for(let k=0;k<=300;k++){
 set('share',k/10)
 const check=(v,msg)=>{if(!v)throw Error([cap,r,k,msg].join(' '))}
 const price=num($('cost'))
 check(price>0&&price<=prev&&$('solverError').hidden,'cost')
 prev=price
 check($('feeCoef').textContent===String(r/2)&&$('storeCoef').textContent===String(cap)&&$('pipeCoef').textContent===k/10+'%','live formula')
 check($('shareOut').value===k/10+'%','level')
 const fees=many('#breakdown dd').map(num)
 check(Math.abs(fees[3]-price)<=.0051&&Math.abs(fees[3]-fees[2]-fees[1]-fees[0])<=.00021,'fees')
 const rows=many('#flows td').map(num)
 const reserves=many('#reserve dd').map(num)
 check(reserves[0]+reserves[1]<=cap+.00101,'reserve')
 for(let j=0;j<2;j++){
 check(Math.abs(rows[j]+rows[j+3]+rows[j+6]-demand[j])<=.00151,'demand')
 check(rows[j*3+2]<=available[j]+reserves[j]*d.retention[j]+.00101,'availability')
 }
 check(rows[1]+rows[3]<=k/1000*(demand[0]+demand[1])+.00101,'pipe')
 check(rows[8]<=reserves[3]+.00101,'peak')
 for(let j=0;j<6;j++)check(Math.abs(num($('v'+j))-rows[j+Math.floor(j/2)])<=.00551,'pipe diagram')
 for(let el of many('#quality td')){const [a,b]=el.textContent.split(' / ').map(Number);check(a<=b,'quality')}
 n++
 }
 }
 return n
 },cap)
 count+=n
 if(errors.length)throw Error(errors[0])
 if(cap%5===0)console.log(cap,count,(Date.now()-start)/1000)
 if(cap%4===3)await p.locator(cap%8===3?'#zh':'#en').click()
 }
 if(count!==390096)throw Error('coverage')
 console.log('COMPLETE',count,b.version())
 }finally{await b.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
