// Stream one solution at a time so an exhaustive run does not write a large dataset.
const {solve}=require('./simplex.js');
const demo=require('./demo.json');
const {once}=require('node:events');
async function main(){
  const full=process.argv.includes('--all');
  for(const capacity of full?Array.from({length:81},(_,i)=>i):[0,42,80]){
    for(const risk of full?Array.from({length:16},(_,i)=>(i+1)/2):[.5,3,8]){
      for(let j=0;j<=300;j+=full?1:10){
        const s=solve(demo.input,j/10,capacity,risk);
        const x=[...s.reserve,s.peak,...s.scenarios.flatMap(a=>a.flow.flat())];
        const line=JSON.stringify([capacity,risk,j,s.total,s.maxViolation,s.dualGap,s.dualError,s.pivots,x]);
        if(!process.stdout.write(line+'\n'))await once(process.stdout,'drain');
      }
    }
  }
}
main().catch(e=>{console.error(e);process.exitCode=1});
