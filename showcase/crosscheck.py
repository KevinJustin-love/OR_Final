"""Compare the local simplex to an independent, unreduced 21-variable HiGHS LP.
Run with Python and Node.js present. --all checks every setting in the browser.
"""
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
import argparse,hashlib,itertools,json,math,subprocess,sys,time
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
P=Path(__file__).resolve().parent

def reference(d):
    c=np.zeros(21)
    c[:2]=d['reserve_cost']
    # x = two reserve amounts, peak, and six deliveries per scenario.
    eq=[];ub=[];be=[];bu=[]
    def constraint(rows,b,rhs,terms):
        row=np.zeros(21)
        for j,a in terms.items():row[j]=a
        rows.append(row);b.append(rhs)
    constraint(ub,bu,0,{0:1,1:1})
    pipes=[]
    for k,s in enumerate(d['scenarios']):
        start=3+6*k
        c[start:start+6]=np.repeat(d['send_cost'],2)*s['prob']
        for j,D in enumerate(s['demand']):
            constraint(eq,be,D,{start+2*i+j:1 for i in range(3)})
            for t in range(2):
                constraint(ub,bu,D*d['limits'][j][t],{start+2*i+j:d['quality'][i][t] for i in range(3)})
        for i,Q in enumerate(s['available']):
            constraint(ub,bu,Q,{start+2*i:1,start+2*i+1:1,i:-d['retention'][i]})
        constraint(ub,bu,0,{start+4:1,start+5:1,2:-1})
        pipes.append((len(bu),sum(s['demand'])))
        constraint(ub,bu,0,{start+1:1,start+2:1})
    assert len(ub)==25 and len(eq)==6
    return c,np.array(ub),np.array(bu,dtype=float),np.array(eq),np.array(be),pipes

def run(full):
    if not __debug__:raise RuntimeError('Do not disable assertions')
    demo=json.loads((P/'demo.json').read_bytes())
    c,A,b,E,f,pipes=reference(demo['input'])
    cmd=['node',str(P/'grid.cjs')]+(['--all'] if full else [])
    caps=range(81) if full else [0,42,80]
    weights=[(j+1)*.5 for j in range(16)] if full else [.5,3,8]
    levels=range(301) if full else range(0,301,10)
    total=len(caps)*len(weights)*len(levels)
    start=time.monotonic()
    errors={'objective':0.,'raw_constraint':0.,'business':0.,'dual_gap':0.,'dual_feasibility':0.,'cost_recomputed':0.}
    max_steps=0;prev=math.inf
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,cwd=P) as proc:
        try:
            for n,(line,key) in enumerate(zip(proc.stdout,itertools.product(caps,weights,levels),strict=True),1):
                cap,risk,j,value,violation,gap,dual,pivots,x=json.loads(line)
                assert (cap,risk,j)==key
                x=np.array(x)
                assert len(x)==21 and np.isfinite(x).all()
                b[0]=cap;c[2]=risk
                for i,D in pipes:b[i]=D*j/1000
                ref=linprog(c,A,b,E,f,method='highs-ipm')
                assert ref.success,(key,ref.message)
                resid=max(float(np.max(A@x-b)),float(np.max(abs(E@x-f))),float(-min(x)),0)
                for label,z in zip(errors,[abs(ref.fun-value),resid,violation,gap,dual,abs(c@x-value)],strict=True):
                    assert math.isfinite(z) and z<=1e-7,(label,z,key)
                    errors[label]=max(errors[label],float(z))
                assert j==0 or value<=prev+1e-7
                prev=value
                max_steps=max(max_steps,pivots)
                if cap==42 and risk==3 and not j%10:
                    assert abs(value-demo['levels'][j//10]['total'])<1e-7
                if n==1000 or not n%25000:print(f'{n}/{total} in {time.monotonic()-start:.1f}s',flush=True)
        finally:
            if sys.exc_info()[0] is not None:proc.kill()
        assert proc.wait()==0 and total==n
    return dict(settings=total,full=full,capacities=len(caps),penalties=len(weights),pipe_limits=len(levels),
                max_iterations=max_steps,largest_absolute_errors=errors,
                simplex_sha256=hashlib.sha256((P/'simplex.js').read_bytes()).hexdigest(),
                demo_sha256=hashlib.sha256((P/'demo.json').read_bytes()).hexdigest())
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--save',type=Path)
    a=parser.parse_args()
    result=run(a.all)
    print(result)
    if a.save:a.save.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf8')

