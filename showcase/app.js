'use strict';
(() => {
const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const data = JSON.parse($('evidence').textContent);
const {demo, tests, risk, course, files} = data;
const media = matchMedia('(prefers-reduced-motion: reduce)');
let lang = 'en', level = 15, scene = 1, filter = 'all', fixes = 0, motion = !media.matches;
let capacity=42, penalty=3, curve=[], threshold=20, selected, dirty=true;
const t = (en,zh) => lang === 'zh' ? zh : en;
const fmt = (value,d=2) => (Math.abs(value)<1e-9 ? 0 : value).toFixed(d);
const pct = (v,d=1) => fmt(v*100,d)+'%';
const press = (root,state) => root.setAttribute('aria-pressed',String(state));
const set = (id,value) => {$(id).textContent=value};
const names = () => t(['Evening','Midday','Morning'],['晚班','中班','早班']);
const scenes = () => t({all:'All cases',JD:'Development',JT:'Held out',JP:'Shared pipe'},{all:'全部任务',JD:'开发题',JT:'留出题',JP:'管线变式'});
const nodes = () => t(['East plant','West plant','Emergency','Cooling','Washing'],['东厂','西厂','应急水','冷却','清洗']);
const icons = {play:'@@PLAY@@',pause:'@@PAUSE@@',arrow:'@@CHEV@@'};
const svgNS='http://www.w3.org/2000/svg';
const hidden = (el,q) => {el.hidden=q};
function download(key,mime){
 const bin=atob(files[key]);
 const url=URL.createObjectURL(new Blob([Uint8Array.from(bin,c=>c.charCodeAt(0))],{type:mime}));
 $(key).href=url;
}

download('code','application/zip');
download('csv','text/csv;charset=UTF-8');
function menu(open){
 $('links').classList.toggle('open',open);
 $('menu').setAttribute('aria-expanded',String(open));
}
$('menu').onclick=e=>{
 const opening=$('menu').getAttribute('aria-expanded')!=='true';
 menu(opening);
 if(opening&&e.detail===0)$('links').querySelector('a').focus({preventScroll:true});
};
$('links').addEventListener('focusout',e=>{
 if($('links').classList.contains('open')&&!$('links').contains(e.relatedTarget)&&e.relatedTarget!==$('menu'))menu(false);
});
document.addEventListener('click',e=>{if(!e.target.closest('#menu'))menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('links').classList.contains('open')){menu(false);$('menu').focus()}});
function motionToggle(){
 document.body.classList.toggle('stopped',!motion);
 $('motion').innerHTML=motion?icons.pause:icons.play;
 press($('motion'),motion);
 $('motion').title=motion?t('Pause flow animation','暂停流动动画'):t('Play flow animation','播放流动动画');
}
$('motion').onclick=()=>{motion=!motion;motionToggle()};
media.addEventListener('change',()=>{motion=!media.matches;motionToggle()});
function svg(name,attrs,content){
 const el=document.createElementNS(svgNS,name);
 for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));
 if(content!=null)el.textContent=content;
 return el;
}
function settings(){
  set('feeCoef',penalty);set('storeCoef',capacity);set('pipeCoef',level+'%');
  const modified=capacity!==42||penalty!==3;
  for(const [id,num] of [['capacity',capacity],['risk',penalty]]){
    $(id+'Out').value=num+(id==='risk'?'×':'');
    $(id).style.setProperty('--share',((num-Number($(id).min))/(Number($(id).max)-Number($(id).min))*100)+'%');
  }
  $('capacity').setAttribute('aria-valuetext',capacity+t(' storage units',' 百吨'));
  $('risk').setAttribute('aria-valuetext',penalty+t(' cost per unit',' 每单位费用'));
  set('params',(modified?t('Custom · ','自定义 · '):'')+t('Storage ','库容 ')+capacity+t('  /  Penalty ','  /  罚金 ')+penalty+'×');
  $('params').classList.toggle('modified',modified);
  set('customNote',t('Changing these settings explores a new problem. Benchmark scores below stay fixed.','调整参数属于探索实验，不会改变下方的基准测试成绩。'));
  const b=document.querySelector('[data-level="15"]');
  b.textContent=modified?t('Compare · 15%','对照 · 15%'):t('Original · 15%','原题 · 15%');
}
function optimize(p){
  const d=ReWater.solve(demo.input,p,capacity,penalty);
  if(capacity===42&&penalty===3&&Number.isInteger(p)&&Math.abs(d.total-demo.levels[p].total)>1e-7)throw Error('Reference mismatch');
  return d;
}
function refreshCurve(){
  const rows=demo.levels.map((z,i)=>optimize(i));
  if(rows.some((v,i)=>i>0&&v.total>rows[i-1].total+1e-7))throw Error('Cost increased when relaxing the pipe');
  // Water quality independently caps East to washing at 30% of washing
  // and West to cooling at 25% of cooling. Thus the 30% setting attains unrestricted cost.
  let lo=0,hi=300;
  while(lo<hi){
    const mid=(lo+hi)>>1;
    if(optimize(mid/10).total<=rows[30].total+1e-7)hi=mid;
    else lo=mid+1;
  }
  threshold=lo/10;
  curve=rows;dirty=false;
}
function plot(){
 const paper=$('costPlot');
 const bottom=curve[30].total,top=curve[0].total;
 const range=Math.max(1,top-bottom);
 const unit=[5,10,20,25,50,100,150,200,250,300,500].find(n=>n>=range/3.3)||500;
 const min=Math.floor(bottom/unit)*unit,max=Math.max(min+unit,Math.ceil(top/unit)*unit);
 const x=p=>36+p/30*261, y=v=>84-70*(v-min)/(max-min);
 const pts=curve.map(z=>[x(z.pct),y(z.total)]);
 const color='#1961b8',l=[x(level),y(selected.total)];
 paper.replaceChildren();
 Array.from({length:1+Math.round((max-min)/unit)},(_,i)=>min+unit*i).forEach(c=>{
   paper.append(svg('path',{d:'M35 '+y(c)+' H301',stroke:'#dbe5ef','stroke-dasharray':'3 3'}));
   paper.append(svg('text',{x:28,y:y(c)+3.5,'text-anchor':'end'},c));
 });
 [0,10,20,30].forEach(p=>paper.append(svg('text',{x:x(p),y:105,'text-anchor':'middle'},p+'%')));
 paper.append(svg('path',{d:'M35 87 L'+pts.join(' L')+' V87 Z',fill:'#1e6bc512'}));
 paper.append(svg('path',{d:'M'+pts.join(' L'),fill:'none',stroke:color,'stroke-linejoin':'round','stroke-width':2.3}));
 paper.append(svg('path',{d:'M'+l+' V87','stroke-dasharray':'2.5 2.5',stroke:'#125299'}));
 paper.append(svg('circle',{cx:l[0],cy:l[1],r:7.8,fill:'#b4d6ff',opacity:.65}));
 paper.append(svg('circle',{cx:l[0],cy:l[1],r:4.7,fill:color,stroke:'white','stroke-width':1.4}));
}
function renderNetwork(v){
 const f=v.flow,flow=f.flat(),who=nodes();
 const sums=[f[0][0]+f[0][1],f[1][0]+f[1][1],...demo.input.scenarios[scene].demand];
 const desc=[];
 flow.forEach((a,i)=>{
   const group=$('p'+i),empty=a<1e-7;
   group.classList.toggle('empty',empty);
   const w=empty?2:3+Math.sqrt(a)*1.25;
   group.querySelector('.base').style.strokeWidth=w;
   group.querySelector('.outline').style.strokeWidth=w+4;
   const v=$('v'+i);
   v.parentNode.classList.toggle('off',empty);
   v.textContent=empty?'0':fmt(a);
   desc.push(who[Math.floor(i/2)]+t(' to ','至')+who[3+i%2]+' '+fmt(a));
 });
 sums.forEach((s,i)=>set('sum'+i,(i<2?t('Sent ','送出 '):t('Demand ','需求 '))+fmt(s,i<2?2:0)));
 set('plantDesc',desc.join(t(', ','，'))+t(' in hundreds of tonnes.','，单位为百吨。'));
}
function drawTables(d,v,s){
 const list=nodes();
 $('flows').innerHTML=v.flow.map((f,i)=>'<tr><th scope="row">'+list[i]+'</th><td>'+fmt(f[0],3)+'</td><td>'+fmt(f[1],3)+'</td><td>'+fmt(f[0]+f[1],3)+'</td></tr>').join('');
 const qs=t(['Chloride','Ammonia-N'],['氯离子','氨氮']);
 $('quality').innerHTML=qs.map((a,g)=>'<tr><th scope="row">'+a+'</th>'+v.concentration.map((q,j)=>'<td>'+fmt(q[g],2)+' / '+demo.input.limits[j][g]+'</td>').join('')+'</tr>').join('');
 set('sceneInfo',names()[scene]+t(' · probability ',' · 概率 ')+pct(s.prob,2));
 const pairs=(id,rows)=>{$(id).innerHTML=rows.map(([name,value])=>'<div><dt>'+name+'</dt><dd>'+value+'</dd></div>').join('')};
 pairs('reserve',[[t('East reserve','东厂备水'),fmt(d.reserve[0],3)],[t('West reserve','西厂备水'),fmt(d.reserve[1],3)],
   [t('Shared flow / limit','共用管线用量 / 上限'),fmt(v.used)+' / '+fmt(v.limit)],[t('Peak emergency use','最坏情形应急用量'),fmt(d.peak,3)]]);
 pairs('breakdown',[[t('Storage cost','备水费'),fmt(d.store,4)],[t('Expected delivery','期望送水费'),fmt(d.send,4)],
   [t('Peak penalty','风险罚金'),fmt(d.risk,4)],[t('Total cost','总费用'),fmt(d.total,4)]]);
 const extra=d.total-curve[30].total;
 const describe=(name,v)=>'<div><span>'+name+'</span><b>'+v+'</b></div>';
 $('certificate').innerHTML=describe(t('Simplex pivots','单纯形换基次数'),d.pivots)+describe(t('Duality gap','对偶间隙'),d.dualGap.toExponential(1))+describe(t('Largest violation','最大业务违反量'),d.maxViolation.toExponential(1));
 const note=extra>1e-7?t('The pipe adds '+fmt(extra,4)+' cost units compared with unrestricted routing. ','与取消管线限制相比，当前管线使费用增加 '+fmt(extra,4)+'。'):t('The cost matches unrestricted routing. ','当前费用与取消管线限制时相同。');
 set('why',note+t('At this storage capacity and penalty, '+threshold+'% is the first tenth-of-a-point setting that attains the unrestricted minimum.','按当前库容和罚金系数，以 0.1 个百分点为步长，首次达到无限制最低费用的档位为 '+threshold+'%。'));
}
function renderDemo(){
 try{
  if(dirty)refreshCurve();
  selected=Number.isInteger(level)?curve[level]:optimize(level);
  hidden($('solverError'),true);
 }catch(err){
  set('solverError',t('Verification failed. The last verified plan is still shown. Reset to try again.','验算未通过，保留上一次通过的结果。请重置后重试。'));
  hidden($('solverError'),false);return;
 }
 settings();
 const d=selected,v=d.scenarios[scene],s=demo.input.scenarios[scene],base=curve[15].total;
 if(Number($('share').value)!==level)$('share').value=level;
 $('share').style.setProperty('--share',level/30*100+'%');
 $('share').setAttribute('aria-valuetext',level+'%');
 $('shareOut').value=level+'%';
 set('cost',fmt(d.total));
 set('currentSettingCost',t('Cost ','费用 ')+fmt(d.total));
 const rel=(d.total-base)/base;
 set('delta',Math.abs(rel)<1e-7?t('at 15% limit','上限 15%'):(rel>0?'+':'−')+pct(Math.abs(rel),2)+t(' vs 15%','（相对 15%）'));
 $('delta').classList.toggle('expensive',rel>1e-7);
 set('announcement',names()[scene]+' · '+level+'% · '+t('Minimum cost ','最低费用 ')+fmt(d.total));
 all('[data-level]').forEach(b=>press(b,Number(b.dataset.level)===level));
 all('[data-scene]').forEach(b=>press(b,Number(b.dataset.scene)===scene));
 plot();renderNetwork(v);drawTables(d,v,s);
}
$('share').oninput=e=>{level=Number(e.target.value);renderDemo()};
all('[data-level]').forEach(b=>b.onclick=()=>{level=Number(b.dataset.level);renderDemo()});
all('[data-scene]').forEach(b=>b.onclick=()=>{scene=Number(b.dataset.scene);renderDemo()});
$('reset').onclick=()=>{level=15;scene=1;capacity=42;penalty=3;$('capacity').value=42;$('risk').value=3;dirty=true;renderDemo()};
$('capacity').oninput=$('risk').oninput=()=>{
 capacity=Number($('capacity').value);penalty=Number($('risk').value);dirty=true;renderDemo();
};
function clickPlot(e){
 const canvas=$('costPlot');
 const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(canvas.getScreenCTM().inverse());
 level=Math.max(0,Math.min(300,Math.round((p.x-36)/261*300)))/10;
 renderDemo();
}
$('costPlot').addEventListener('pointerdown',e=>{
 if(!e.isPrimary||e.button!==0)return;
 $('costPlot').setPointerCapture(e.pointerId);clickPlot(e);
});
$('costPlot').addEventListener('pointermove',e=>{
 if(e.isPrimary && $('costPlot').hasPointerCapture(e.pointerId))clickPlot(e);
});
$('savePlan').onclick=()=>{
 if(!$('solverError').hidden)return;
 const inputs={...demo.input,capacity,risk:penalty,pipe:level/100};
 const payload={title:'ReWater',source:'browser simplex',units:{volume:'100 tonnes',concentration:'mg/L',prices:'unspecified cost units'},
   inputs,solution:selected};
 const link=document.createElement('a');
 const src=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)+'\n'],{type:'application/json'}));
 link.href=src;link.download='ReWater-'+level+'pct-'+capacity+'units-'+penalty+'x.json';
 document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(src),30000);
};
$('inspect').onclick=()=>{
 const open=$('details').hidden;
 $('inspect').setAttribute('aria-expanded',String(open));hidden($('details'),!open);
};
function renderCourse(){
 const rows=[
  ['A',t('Full supply','足量供水'),t('Five methods delivered 9,303.3 m³ with no shortage. The minimum cost was 6,011.54.','五种方法均通过验算，供水 9,303.3 m³，无缺水，最低费用 6,011.54。')],
  ['B',t('Reduced capacity','供应削减'),t('With capacity at 75%, the unavoidable shortfall was 137.475 m³. Cost rose to 8,789.97.','供给能力降到 75% 后，至少缺水 137.475 m³。费用增至 8,789.97。')],
  ['C',t('Lane closure','线路停运'),t('The plan rerouted deliveries around the closed lane and still met demand at a cost of 6,113.95.','绕开停运线路后仍可满足需求，费用为 6,113.95。')],
  ['D1',t('Invalid input','输入无效'),t('A minimum service fraction of 1.2 exceeded the allowed range. The input check stopped the run.','最低服务比例 1.2 超过合法上限，输入检查终止流程。')],
  ['D2',t('No feasible route','结构不可行'),t('User 03 required at least 683.82 m³ but had no incoming route. The workflow rejected the instance before optimization.','用户 03 的最低供水量为 683.82 m³，但无可用入线。流程在优化前判定不可行。')],
  ['E',t('Verified repair','修复复验'),t('The proposed repair changed seven coefficients and restored compliance at a cost of 6,011.54.','修复只改动七个系数，水质恢复合规，总费用回到 6,011.54。')]
 ];
 $('course').innerHTML=rows.map(([id,a,b])=>'<div><span class="caseCode">'+id+'</span><div><b>'+a+'</b><p>'+b+'</p></div></div>').join('');
 $('tdsFig').innerHTML=[[t('Before repair','修复前'),course.before,'bad'],[t('Permitted limit','上限'),course.limit,'limit'],[t('After repair','修复后'),course.after,'ok']].map(([title,v,cl])=>'<div class="barRow"><div class="line"><span>'+title+'</span><b>'+fmt(v)+'</b></div><div class="barTrack"><span class="'+cl+'" style="width:'+v/11+'%"></span></div></div>').join('');
}
let pinned=null;
function renderPairs(sample){
 const picker=$('pickPair');
 picker.replaceChildren(new Option(t('Inspect a trial…','选择一组实验…'),''));
 sample.forEach((r,j)=>picker.add(new Option(r.model+' · '+r.task,j.toString())));
 picker.onchange=()=>select(picker.value===''?null:Number(picker.value));
 const layer=document.createElement('div');
 layer.id='pairLayer';
 layer.setAttribute('role','group');
 layer.setAttribute('aria-describedby','pairHint');
 layer.setAttribute('aria-label',t('Inspect matched trials','核对配对实验'));
 const status=t({correct:'pass',structure:'structural mismatch',truncated:'truncated',missing:'no matrix'},{correct:'通过',structure:'结构不符',truncated:'截断',missing:'无矩阵'});
 function select(i,focus=false){
   pinned=i;picker.value=i===null?'':String(i);
   hidden($('trialPanel'),i===null);
   const labels=layer.querySelectorAll('button');
   labels.forEach((b,j)=>{press(b,j===i);b.tabIndex=j===(i??0)?0:-1});
   all('[data-column]').forEach(v=>v.classList.toggle('emphasize',+v.dataset.column===i));
   if(i===null)return;
   const a=sample[i];set('trialName',a.model+' · '+a.task+'  /  '+scenes()[a.task]);
   let text=t('Closed book','闭卷')+' '+status[a.C]+'   ·   '+t('Replay','重算')+' '+status[a.R]+'   ·   '+t('Assisted','辅助')+' '+status[a.M];
   if(a.C==='structure')text+=t('. Two omitted supply bounds were redundant on this input.','。闭卷省略的两条供给约束在原题中冗余。');
   if(a.M==='structure')text+=t('. All three peak inequalities were reversed.','。三条峰值不等式方向全写反了。');
   set('trialDetail',text);
   if(focus)labels[i].focus({preventScroll:true});
 }
 sample.forEach((r,i)=>{
  const btn=document.createElement('button');btn.type='button';
  const label=r.model+' · '+r.task+' / C '+status[r.C]+' / R '+status[r.R]+' / M '+status[r.M];
  btn.setAttribute('aria-label',label);
  btn.setAttribute('aria-controls','trialPanel');
  btn.title=label;
  btn.onclick=()=>select(pinned===i?null:i);
  btn.onkeydown=e=>{
   if(!['ArrowLeft','ArrowRight','Home','End','Escape'].includes(e.key))return;
   e.preventDefault();
   if(e.key==='Escape'){select(null);return}
   select(e.key==='Home'?0:e.key==='End'?sample.length-1:(i+(e.key==='ArrowLeft'?-1:1)+sample.length)%sample.length,true);
  };
  layer.append(btn);
 });
 $('bars').append(layer);
 $('bars').onclick=e=>{const i=e.target.dataset.column;if(i!==undefined)select(+i===pinned?null:+i)};
 $('closeTrial').onclick=()=>{const active=layer.children[pinned??0];select(null);(layer.offsetWidth?active:picker).focus({preventScroll:true})};
 select(pinned!==null&&pinned<sample.length?pinned:null);
}
function renderResults(){
 const groupCode=r=>r.C==='correct'?(r.M==='correct'?0:1):(r.M==='correct'?2:3);
 const sample=tests.filter(r=>filter==='all'||r.task===filter).sort((a,b)=>groupCode(a)-groupCode(b));
 const n=sample.length;
 const methods=['C','R','M'],keys=t(['Closed book','Matrix replay','Solver assisted'],['闭卷求解','原矩阵重算','求解器辅助']);
 const number=(a,k)=>a.filter(v=>v[k]==='correct').length;
 all('[data-filter]').forEach(b=>press(b,b.dataset.filter===filter));
 $('bars').innerHTML=methods.map((k,i)=>{
  const ok=number(sample,k),ratio=100*ok/n;
  return '<div class="barItem"><div class="name"><span>'+k+'</span>'+keys[i]+'</div><div class="segments" aria-hidden="true">'+sample.map((item,j)=>'<i data-column="'+j+'" class="'+(item[k]==='correct'?'yes':'no')+'"></i>').join('')+'</div><div class="metric"><span>'+ok+' / '+n+'</span><b>'+fmt(ratio,Number.isInteger(ratio)?0:1)+'%</b></div></div>'
 }).join('');
 renderPairs(sample);
 const message={
 all:t('Six trials gained a pass and one lost it. Five of the six gains followed a truncated closed-book answer. The two requests also differed in output length and sampling.','六组由未通过转为通过，一组反向变化。六组新增通过中有五组原先截断。两次请求的输出要求与采样也不同。'),
 JD:t('Two additional submissions passed. One closed-book response was truncated. The other omitted two constraints that were redundant for this specific input.','两组新增通过。一份闭卷答卷被截断，另一份省略了在这组输入下冗余的两条约束。'),
 JT:t('Three truncated responses were followed by passes. One model passed closed book but was truncated when it only had to submit a formulation.','三份原先截断的答卷在辅助组通过，另有一个模型闭卷通过，只提交模型时反而被截断。'),
 JP:t('One additional submission passed. Of the two remaining failures, one reversed three risk bounds and the other was truncated.','一组新增通过。另两组未通过，其中一份写反三条风险约束，另一份被截断。')
 };
 set('change',message[filter]);
 set('which',scenes()[filter]+t(' · '+n+' matched trials. Cells show passes / attempts.',' · '+n+' 对实验。单元格为通过数 / 尝试数。'));
 const status=t({correct:'Pass',structure:'Structure',truncated:'Truncated',missing:'No matrix'},{correct:'通过',structure:'结构不符',truncated:'截断',missing:'无矩阵'});
 $('byModel').tBodies[0].innerHTML=[...new Set(tests.map(a=>a.model))].filter(name=>sample.some(row=>row.model===name)).map(model=>{
  const rows=sample.filter(r=>r.model===model);
  return '<tr><th scope="row">'+model+'</th>'+methods.map(k=>'<td>'+number(rows,k)+' / '+rows.length+(filter==='all'?'':'<small>'+status[rows[0][k]]+'</small>')+'</td>').join('')+'</tr>'
 }).join('');
}
all('[data-filter]').forEach(b=>b.onclick=()=>{filter=b.dataset.filter;pinned=null;renderResults()});
let series='all';
const thousands=n=>n.toLocaleString('en-US');
function renderNumerics(){
 const {mutations,views}=data.stats;
 const row=(a,b,c)=>'<tr><th scope="row">'+a+'</th><td>'+thousands(b)+'</td><td>'+thousands(c)+'</td></tr>';
 const labels=t(['Cost alone','Cost and feasibility','Constraint structure'],['只核费用','费用与可行性','约束结构']);
 $('faultRows').innerHTML=labels.map((a,i)=>row(a,mutations.omit[i],mutations.reverse[i])).join('');
 all('[data-series]').forEach(b=>press(b,b.dataset.series===series));
 const v=views[series];
 $('cgRows').innerHTML=row(t('Fallbacks','回退次数'),...v.falls)+row(t('Cases with a fallback','发生回退的算例'),...v.any)+row(t('CG steps','CG 步数'),...v.steps);
 const drop=pct(1-v.falls[1]/v.falls[0]);
 set('seriesNote',t('Across '+thousands(v.n)+' pairs, total fallbacks fell by '+drop+'. '+thousands(v.less)+' problems needed fewer fallbacks, '+v.same+' stayed the same and '+v.more+' needed more.',
 '在 '+thousands(v.n)+' 对算例中，回退总次数下降 '+drop+'。其中 '+thousands(v.less)+' 对回退减少，'+v.same+' 对持平，'+v.more+' 对增加。'));
}
all('[data-series]').forEach(b=>b.onclick=()=>{series=b.dataset.series;renderNumerics()});
function renderRisk(){
 const r=risk[fixes],water=Math.max(...r.waters);
 for(let i=0;i<3;i++){
    const fixed=!!(fixes&(1<<i)),b=$('fix'+i);
    press(b,fixed);
    b.innerHTML=names()[i]+'<em>w '+(fixed?'≥':'≤')+' q<sub>'+(i+1)+'</sub></em>';
    b.setAttribute('aria-label',b.textContent+t(' · toggle peak bound',' · 切换峰值约束'));
 }
 $('riskValues').innerHTML=[[t('Solver cost','矩阵最优费用'),r.value],[t('Audited cost','按实际用水计费'),r.total]].map(([k,v])=>'<div>'+k+'<strong>'+fmt(v,4)+'</strong></div>').join('');
 set('riskNote',r.passed?t('All three bounds now hold. The audited cost reaches the true optimum.','三条约束均已改正，业务回算费用达到真正的最优值。'):r.error<1e-5?
    t('The peak is correct, but the remaining reversed bound rules out a cheaper plan.','峰值核算正确，但剩余的一条反向约束排除了更便宜的调度。'):
    t('The model reports a peak w of '+fmt(r.w)+'. Actual emergency use peaks at '+fmt(water)+'.','模型填报的峰值 w 为 '+fmt(r.w)+'，实际应急用量峰值为 '+fmt(water)+'。'));
 $('fixAll').innerHTML=fixes===7?t('Return to original','恢复原答卷')+' ↺':t('Correct all three','全部纠正')+' →';
}
for(let i=0;i<3;i++){
  const b=document.createElement('button');b.id='fix'+i;b.type='button';
  b.onclick=()=>{fixes^=1<<i;renderRisk()};$('signs').append(b);
}
$('fixAll').onclick=()=>{fixes=fixes===7?0:7;renderRisk()};
$('restore').onclick=()=>{fixes=0;renderRisk()};
function mixExperiment(){
 const r=Number($('mix').value)/100, y=2*r/3, z=3.5*(1-r);
 const base=6*(2+r+y)+4*(2-r+z)+3*(4-y-z);
 const m=Math.min(r+y,2);
 const one=base-5*(2+m)-2*(2-m),two=base-10-2*(2-r+z);
 const gap=Math.abs(two-one);
 $('mix').style.setProperty('--share',pct(r,0));
 $('mixWeight').value=pct(r,0);
 set('priceOne',fmt(one,3));set('priceTwo',fmt(two,3));set('mixGap',fmt(gap,3));
 const pass=gap>=7-1e-8;
 $('mixVerdict').classList.toggle('pass',pass);
 set('mixVerdict',pass?t('The gap reaches 7. This endpoint is optimal.','费用差达到 7，该端点为最优试验。'):t('The gap falls below 7. The two experiments separate costs in opposite directions.','费用差小于 7。两组试验使费用沿相反方向拉开，混合后差距缩小。'));
}
$('mix').oninput=mixExperiment;
all('[data-mix]').forEach(b=>b.onclick=()=>{$('mix').value=b.dataset.mix;mixExperiment()});
function renderCases(){
 const cases=[
 ['I',t('Identify a hidden network rule','辨认未知管网规则'),t('1 prompt · proof','1 条指令 · 证明'),
 t('Two networks cost exactly 18 under the original demand. Redistribute demand at minimum experimental cost so their optimal delivery costs differ by at least seven. Prove that no cheaper experiment exists and find every minimizer.','两种管网在原需求下费用均为 18。以最低试验费重新分配需求，让两者的最优送水费用相差至少 7。证明不存在更便宜的试验，并找出全部最优方案。'),
 t('The minimum fee is 7. There are two optimal experiments. All six submissions found both, but two proofs lost points in a blind review.','最低试验费为 7，恰有两个最优试验。六份答卷均找对了两个试验，其中两份在匿名评阅中因证明不完整被扣分。')],
 ['JD',t('Reserve before supply is known','供水未知时的备水决策'),t('2 prompts · 2 scenarios','2 条指令 · 2 种情形'),
 t('Two water sources share 45 storage units. Reserve once, then dispatch water in either a normal or an alert scenario. Meet the chloride and ammonia limits for both workshops.','两种水源共用 45 单位储水容量。先统一备水，平日或预警情形出现后再调度，同时满足两间车间的氯离子与氨氮限制。'),
 t('Minimum cost 307.9125. Two supply bounds are redundant here, but become essential when supply falls.','最低费用为 307.9125。两条供给限制在当前数据下冗余，供应下降时却会影响调度。')],
 ['JT',t('Transfer to a third scenario','扩展到三种供水情形'),t('2 prompts · held out','2 条指令 · 留出题'),
 t('The held-out case changes capacities, demand, retention and probabilities. The first decision has to work across three mutually exclusive shifts. Emergency use is penalized at its maximum across shifts.','留出题改变了供给、需求、留存率与概率。事前决策必须覆盖三种互斥的班次情形，并按最大应急用水量计入罚金。'),
 t('Minimum cost 296.2498. If separate reserves were allowed after observing each scenario, the lower bound would be 168.7277.','最低费用为 296.2498。若放宽时序，允许知道情形后分别备水，则费用下界为 168.7277。')],
 ['JP',t('Limit the shared pipe','限制共用管线'),t('2 prompts · paired variant','2 条指令 · 配对变式'),
 t('Using the same data as JT, limit East-to-washing and West-to-cooling deliveries together to 15% of each shift’s total demand. This is the example in the interactive figure.','沿用 JT 的数据，东厂到清洗及西厂到冷却的两条路线合计最多占当班需求的 15%。交互演示使用的正是这一题。'),
 t('Minimum cost 319.4023. Storage is fully used, and the pipe adds 23.1525 cost units compared with JT.','最低费用为 319.4023。储水容量全部用满，共用管线限制使费用比 JT 增加 23.1525。')]
 ];
 const experiment=$('experiment');
 const expanded=new Set(all('#cases > details[open]').map(x=>x.id));
 $('cases').innerHTML=cases.map(([id,title,tag,p,a])=>'<details id="case-'+id+'" '+(expanded.has('case-'+id)?'open':'')+'><summary><span class="caseCode">'+id+'</span><span>'+title+'</span><span class="caseHint">'+tag+'</span>'+icons.arrow+'</summary><div class="caseBody"><p>'+p+'</p><strong>'+a+'</strong></div></details>').join('');
 $('case-I').querySelector('.caseBody').append(experiment);mixExperiment();
}
all('[data-study]').forEach(b=>b.onclick=()=>{
 all('[data-study]').forEach(k=>press(k,k===b));
 all('.studies figure').forEach((f,i)=>hidden(f,i!==Number(b.dataset.study)));
});
function language(next){
 all('[data-alt]').forEach(el=>el.alt=el.dataset.alt.split('|')[next==='en'?0:1]);
 lang=next;document.documentElement.lang=t('en','zh-Hans');
 document.title=t('ReWater · Can Language Models Plan Industrial Water Reuse?','ReWater · 大语言模型能规划好工业再生水分配吗？');
 press($('en'),lang==='en');press($('zh'),lang==='zh');
 all('[data-en]').forEach(e=>e.textContent=e.dataset[lang]);
 all('[data-label]').forEach(e=>e.setAttribute('aria-label',e.dataset.label.split('|')[lang==='en'?0:1]));
 $('shiftInputs').innerHTML=[2,1,0].map(i=>{
   const s=demo.input.scenarios[i];
   return '<tr><th scope="row">'+names()[i]+'</th><td>'+pct(s.prob,2)+'</td><td>'+s.available.join(' / ')+'</td><td>'+s.demand.join(' / ')+'</td></tr>';
 }).join('');
 motionToggle();renderDemo();renderCourse();renderResults();renderNumerics();renderRisk();renderCases();
}
function switchLanguage(next){
 if(lang===next)return;
 const markers=all('main section, main h2, main h3, main figure, main .caseStudy, main .riskDemo, main .takeaways, main details, main .access');
 const at=markers.filter(x=>x.getBoundingClientRect().height>0&&x.getBoundingClientRect().top<=150).at(-1);
 const before=at?.getBoundingClientRect().top;
 language(next);
 const update=at?.isConnected?at:at?.id?$(at.id):null;
 if(update)scrollBy({top:update.getBoundingClientRect().top-before,behavior:'instant'});
}
$('en').onclick=()=>switchLanguage('en');
$('zh').onclick=()=>switchLanguage('zh');
function highlight(){
 const items=all('#links a');
 const current=items.filter(a=>$(a.hash.slice(1)).getBoundingClientRect().top<window.innerHeight*.38).at(-1);
 items.forEach(a=>{if(a===current)a.setAttribute('aria-current','location');else a.removeAttribute('aria-current')});
}
// Expand paper tables only while the browser prepares a printout.
const paperDetails=new Map();
window.addEventListener('beforeprint',()=>{
 if(paperDetails.size)return;
 all('.disclosure, #cases > details').forEach(d=>{paperDetails.set(d,d.open);d.open=true});
});
window.addEventListener('afterprint',()=>{
 paperDetails.forEach((open,d)=>d.open=open);paperDetails.clear();
});
window.addEventListener('scroll',highlight,{passive:true});
window.addEventListener('resize',highlight);
language('en');highlight();
})();
