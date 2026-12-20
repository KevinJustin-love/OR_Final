/* ReWater browser demo. Dense primal simplex for a specific reservation model.
   No external runtimes. A real solver, separate from the archived Python runs. */
const ReWater = (() => {
  'use strict';
  const zero=n=>new Float64Array(n);
  const dot=(a,b)=>{let v=0;for(let j=0;j<a.length;j++)v+=a[j]*b[j];return v};
  function insist(ok,reason){if(!ok)throw new Error(reason)}
  const finite=Number.isFinite;
  const nonneg=x=>Math.abs(x)<1e-10?0:x;

  // Maximize c*x, A*x <= b, x >= 0. The origin must be feasible.
  // Each strictly improving pivot uses Bland's variable ordering to resolve ties.
  function simplex(A,b,c){
    const m=A.length,n=c.length,last=n+m,dim=last+1;
    const table=Array.from({length:m+1},()=>zero(dim));
    const cost=table[m],basis=new Int32Array(m);
    for(let i=0;i<m;i++){
      insist(b[i]>=-1e-9 && finite(b[i]),'Origin is not feasible');
      basis[i]=n+i;
      table[i].set(A[i]);table[i][n+i]=1;table[i][last]=Math.max(0,b[i]);
    }
    for(let j=0;j<n;j++)cost[j]=-c[j];
    let pivots=0;
    while(true){
      let enter=-1;
      for(let j=0;j<last;j++)if(cost[j]<-1e-10){enter=j;break}
      if(enter<0)break;
      let leave=-1,theta=Infinity;
      for(let i=0;i<m;i++){
        const a=table[i][enter];
        if(a<=1e-11)continue;
        const t=Math.max(0,table[i][last])/a;
        if(t<theta-1e-10 || (Math.abs(t-theta)<=1e-10 && basis[i]<basis[leave])){
          theta=t;leave=i;
        }
      }
      insist(leave>=0,'No leaving variable');
      insist(++pivots<=3000,'Pivot limit exceeded');
      const row=table[leave],p=row[enter];
      for(let j=0;j<dim;j++)row[j]/=p;
      row[enter]=1;
      for(let i=0;i<=m;i++){
        if(i===leave)continue;
        const values=table[i],factor=values[enter];
        if(factor===0)continue;
        for(let j=0;j<dim;j++)values[j]-=factor*row[j];
        values[enter]=0;
      }
      basis[leave]=enter;
    }
    const x=zero(n);
    for(let i=0;i<m;i++)if(basis[i]<n)x[basis[i]]=nonneg(table[i][last]);
    const dual=cost.slice(n,last);
    // Check the original rows, the dual lower limits A^T u >= c and equality of objectives.
    let primalError=Math.max(0,-Math.min(...x)),dualError=Math.max(0,-Math.min(...dual));
    for(let i=0;i<m;i++)primalError=Math.max(primalError,dot(A[i],x)-b[i]);
    for(let j=0;j<n;j++){
      let lhs=0;
      for(let i=0;i<m;i++)lhs+=A[i][j]*dual[i];
      dualError=Math.max(dualError,c[j]-lhs);
    }
    const value=dot(c,x),bound=dot(b,dual),gap=Math.abs(value-bound);
    insist(Math.max(primalError,dualError,gap)<1e-7,'Failed LP certificate');
    return {x,value,bound,gap,pivots,dualError,primalError};
  }

  function formulate(input,pct,cap,rho){
    const {scenarios,retention,quality,limits,send_cost:prices,reserve_cost:fees}=input;
    insist(scenarios.length===3 && finite(pct) && pct>=0 && pct<=30 && finite(cap) && cap>=0 && cap<=80
            && finite(rho) && rho>=0.5 && rho<=8,'Outside demonstration bounds');
    const n=3+4*scenarios.length,c=zero(n),A=[],b=[];
    const row=(indices,rhs)=>{
      const a=zero(n);
      for(const [j,v] of indices)a[j]=v;
      A.push(a);b.push(rhs);
    };
    // The first two decisions are common reserves, y = Dmax - peak is the third.
    // With all four recycled flows zero, emergency deliveries exactly meet demand.
    const maxD=Math.max(...scenarios.map(s=>s.demand[0]+s.demand[1]));
    let constant=rho*maxD;
    c[0]=-fees[0];c[1]=-fees[1];c[2]=rho;
    row([[0,1],[1,1]],cap);
    row([[2,1]],maxD);
    scenarios.forEach(({demand,prob,available},s)=>{
      const k=3+s*4,D=demand[0]+demand[1];
      constant+=prob*prices[2]*D;
      for(let i=0;i<2;i++){
        row([[k+2*i,1],[k+2*i+1,1],[i,-retention[i]]],available[i]);
        c[k+i*2]=c[k+i*2+1]=prob*(prices[2]-prices[i]);
      }
      for(let j=0;j<2;j++){
        row([[k+j,1],[k+2+j,1]],demand[j]);
        for(let g=0;g<2;g++){
          const q=quality[2][g];
          row([[k+j,quality[0][g]-q],[k+2+j,quality[1][g]-q]],demand[j]*(limits[j][g]-q));
        }
      }
      row([[k+1,1],[k+2,1]],D*pct/100);
      row([[2,1],[k,-1],[k+1,-1],[k+2,-1],[k+3,-1]],maxD-D);
    });
    return {A,b,c,maxD,constant};
  }

  // Physical checks consume only the raw input, the proposed dispatch and the selected settings.
  function audit(d,pct,cap,rho,reserve,plans){
    const store=reserve[0]*d.reserve_cost[0]+reserve[1]*d.reserve_cost[1];
    let peak=0,send=0,violation=Math.max(0,-reserve[0],-reserve[1],reserve[0]+reserve[1]-cap);
    const scenarios=d.scenarios.map((s,k)=>{
      const flow=plans[k];
      let cost=0;
      for(let i=0;i<3;i++){
        const supplied=flow[i][0]+flow[i][1];
        cost+=d.send_cost[i]*supplied;
        violation=Math.max(violation,-flow[i][0],-flow[i][1]);
        if(i<2)violation=Math.max(violation,supplied-s.available[i]-d.retention[i]*reserve[i]);
      }
      const concentration=s.demand.map((demand,j)=>{
        const volume=flow.reduce((v,f)=>v+f[j],0);
        violation=Math.max(violation,Math.abs(volume-demand));
        insist(volume>0,'Bad delivery volume');
        return d.limits[j].map((max,g)=>{
          const value=flow.reduce((v,f,i)=>v+d.quality[i][g]*f[j],0)/volume;
          violation=Math.max(violation,value-max);
          return value;
        });
      });
      const used=flow[0][1]+flow[1][0],limit=pct*(s.demand[0]+s.demand[1])/100;
      violation=Math.max(violation,used-limit);
      const water=flow[2][0]+flow[2][1];
      peak=Math.max(peak,water);send+=s.prob*cost;
      return {flow,water,used,limit,cost,concentration};
    });
    const risk=peak*rho;
    insist(violation<1e-7 && finite(store+send+risk),'Failed physical check');
    return {scenarios,reserve,store,send,risk,total:store+send+risk,peak,maxViolation:violation};
  }

  function solve(input,pct,cap=42,rho=3){
    const {A,b,c,maxD,constant}=formulate(input,pct,cap,rho);
    const result=simplex(A,b,c);
    const reserve=[result.x[0],result.x[1]];
    const plans=input.scenarios.map((s,i)=>{
      const k=3+i*4;
      const f=Array.from(result.x.slice(k,k+4));
      return [[f[0],f[1]],[f[2],f[3]],s.demand.map((d,j)=>nonneg(d-f[j]-f[j+2]))];
    });
    const checked=audit(input,pct,cap,rho,reserve,plans);
    const dualGap=Math.abs(checked.total-(constant-result.bound));
    insist(dualGap<1e-7 && Math.abs(checked.peak-(maxD-result.x[2]))<1e-7,'Price or peak mismatch');
    return {...checked,pct,dualGap,dualError:result.dualError,pivots:result.pivots};
  }
  return {solve,audit};
})();
if(typeof module!=='undefined' && typeof module.exports!=='undefined')module.exports=ReWater;
