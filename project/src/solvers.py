"""Lecture algorithms. HiGHS is used only in named references and IPM initialization."""
import time,warnings
import numpy as np
from scipy.optimize import linprog
from scipy import linalg
from model import matrices,scaled

MAX_ITER=6000

def residuals(A,b,c,x,y=None,s=None):
    d=dict(primal_residual=float(np.linalg.norm(A@x-b,np.inf)),min_x=float(x.min()),objective=float(c@x))
    if y is not None and s is not None:
        d.update(dual_residual=float(np.linalg.norm(A.T@y+s-c,np.inf)),min_s=float(s.min()),
                 gap=float(x@s),objective_gap=float(c@x-b@y),dual_objective=float(b@y))
    return d

def highs(model,method):
    start=time.perf_counter();A,b,c=matrices(model)
    r=linprog(c,A_eq=A,b_eq=b,bounds=(0,None),method=method.replace('_','-'),
        options=dict(primal_feasibility_tolerance=1e-9,dual_feasibility_tolerance=1e-9,ipm_optimality_tolerance=1e-10))
    result=dict(status={0:'optimal',2:'infeasible',3:'unbounded'}.get(r.status,'solver_failed'),message=r.message,
                elapsed_s=time.perf_counter()-start,iterations=int(r.nit),crossover_iterations=int(getattr(r,'crossover_nit',0)))
    if r.x is not None:
        y=np.array(r.eqlin.marginals);s=np.array(r.lower.marginals)
        result.update(x=r.x.tolist(),y=y.tolist(),s=s.tolist(),**residuals(A,b,c,r.x,y,s))
    return result

def simplex(model):
    start=time.perf_counter();A0,b0,c0=matrices(model);A,b,c,row,col,cost=scaled(A0,b0,c0)
    sign=np.where(b<0,-1.,1.);A=sign[:,None]*A;b=sign*b
    m,n=A.shape
    T=np.column_stack([A,np.eye(m),b]);E=np.eye(m);basis=list(range(n,n+m));trace=[]
    def pivot(p,j):
        nonlocal T,E
        q=T[p,j];T[p]/=q;E[p]/=q
        factors=T[:,j].copy();factors[p]=0
        T-=factors[:,None]*T[p];E-=factors[:,None]*E[p]
        basis[p]=int(j)
    def phase(costs,label):
        for it in range(20000):
            cb=costs[basis];reduced=costs-cb@T[:,:-1];reduced[basis]=0
            negative=np.flatnonzero(reduced < -1e-10)
            if not len(negative):return 'optimal',it,float(cb@T[:,-1])
            j=int(negative[0]);possible=np.flatnonzero(T[:,j]>1e-11)
            if not len(possible):return 'unbounded',it,None
            ratios=T[possible,-1]/T[possible,j];theta=float(ratios.min())
            tied=possible[np.abs(ratios-theta)<=1e-10*max(1,abs(theta))]
            p=int(min(tied,key=lambda i:basis[i]));leaving=basis[p]
            trace.append(dict(phase=label,enter=j,leave=leaving,ratio=theta,objective=float(cb@T[:,-1])))
            pivot(p,j)
        return 'iteration_limit',20000,None
    ca=np.r_[np.zeros(n),np.ones(m)]
    status,p1,v1=phase(ca,'I')
    if status!='optimal' or v1>1e-8:
        y_aux=(E.T@ca[basis])*sign*row
        return dict(status='infeasible' if status=='optimal' else status,phase1=p1,phase2=0,phase1_value=v1,
                    certificate=dict(auxiliary_dual=y_aux.tolist(),scaled_dual_rhs=float((E.T@ca[basis])@b)),
                    elapsed_s=time.perf_counter()-start,trace=trace)
    cleanup=0;redundant=0
    for p in range(len(basis)-1,-1,-1):
        if basis[p]>=n:
            candidates=[j for j in range(n) if j not in basis and abs(T[p,j])>1e-10]
            if candidates:pivot(p,candidates[0]);cleanup+=1
            else:
                T=np.delete(T,p,0);E=np.delete(E,p,0);basis.pop(p);redundant+=1
    T=np.column_stack([T[:,:n],T[:,-1]])
    status,p2,_=phase(c,'II')
    result=dict(status=status,phase1=p1,phase2=p2,cleanup_pivots=cleanup,redundant_rows=redundant,
                phase1_value=v1,trace=trace)
    if status=='optimal':
        # Re-solve in the untransformed scaled system, never polish with a solver.
        B=A[:,basis]
        xb=linalg.lstsq(B,b,cond=1e-13)[0] if redundant else linalg.solve(B,b)
        z=np.zeros(n);z[basis]=xb
        ys=(E.T@c[basis])*sign
        x=col*z;y=row*cost*ys;s=c0-A0.T@y
        result.update(x=x.tolist(),y=y.tolist(),s=s.tolist(),basis=basis,**residuals(A0,b0,c0,x,y,s))
        if result['primal_residual']>1e-6 or result['min_x'] < -1e-6 or result['min_s'] < -1e-6:result['status']='numerical_failure'
    result['elapsed_s']=time.perf_counter()-start
    return result

def pcg(M,h,rtol=1e-10,atol=1e-14):
    z=np.zeros_like(h);r=h.copy();diag=np.diag(M)
    target=max(atol,rtol*np.linalg.norm(h))
    if np.linalg.norm(r)<=target:return z,0,True,float(np.linalg.norm(r))
    pre=r/diag;p=pre.copy();rho=r@pre
    for k in range(1,3*len(h)+1):
        mp=M@p;curvature=float(p@mp)
        if curvature<=0 or not np.isfinite(curvature):return z,k,False,float(np.linalg.norm(r))
        alpha=rho/curvature;z+=alpha*p;r-=alpha*mp
        # True residual prevents optimistic recursive stopping.
        if np.linalg.norm(r)<=target:
            r=h-M@z
            if np.linalg.norm(r)<=target:return z,k,True,float(np.linalg.norm(r))
        pre=r/diag;new=r@pre;p=pre+(new/rho)*p;rho=new
    return z,k,False,float(np.linalg.norm(h-M@z))

def ipm(model,use_cg=False):
    start=time.perf_counter();A0,b0,c0=matrices(model);A,b,c,row,col,cost=scaled(A0,b0,c0);m,n=A.shape
    # Maximize a common positive lower bound; t is capped to make both auxiliary LPs bounded.
    cp=np.r_[np.zeros(n),-1.]
    p=linprog(cp,A_ub=np.column_stack([-np.eye(n),np.ones(n)]),b_ub=np.zeros(n),
              A_eq=np.column_stack([A,np.zeros(m)]),b_eq=b,bounds=[(0,None)]*n+[(0,1)],method='highs-ds',
              options=dict(primal_feasibility_tolerance=1e-9,dual_feasibility_tolerance=1e-9))
    cd=np.r_[np.zeros(m+n),-1.]
    d=linprog(cd,A_ub=np.column_stack([np.zeros((n,m)),-np.eye(n),np.ones(n)]),b_ub=np.zeros(n),
              A_eq=np.column_stack([A.T,np.eye(n),np.zeros(n)]),b_eq=c,
              bounds=[(None,None)]*m+[(0,None)]*n+[(0,1)],method='highs-ds',
              options=dict(primal_feasibility_tolerance=1e-9,dual_feasibility_tolerance=1e-9))
    if not p.success or not d.success or min(p.x[-1],d.x[-1])<=1e-10:
        return dict(status='initialization_failed',message='No strictly feasible primal-dual start; not a claim of infeasibility',
                    auxiliary_status=[int(p.status),int(d.status)],elapsed_s=time.perf_counter()-start)
    x=p.x[:n].copy();y=d.x[:m].copy();s=d.x[m:m+n].copy()
    initialization=dict(primal_margin=float(p.x[-1]),dual_margin=float(d.x[-1]),
                        x=x.tolist(),y=y.tolist(),s=s.tolist(),elapsed_s=time.perf_counter()-start,
                        row_scale=row.tolist(),column_scale=col.tolist(),objective_scale=cost)
    trace=[];linear_s=0.;cg_steps=0;fallbacks=0;fallback_reasons={};protections=0
    def neighborhood(xx,ss):
        tau=float(xx@ss/n)
        return float(np.linalg.norm(xx*ss-tau)/tau)
    def newton(mu,try_cg=False):
        nonlocal linear_s,cg_steps,fallbacks
        rp=b-A@x;rd=c-A.T@y-s;rc=mu-x*s
        M=(A*(x/s)[None,:])@A.T;h=rp-A@((rc-x*rd)/s)
        tick=time.perf_counter();reason=None;cg_count=0;inner=None
        if try_cg:
            dy,cg_count,ok,inner=pcg(M,h);cg_steps+=cg_count
            if not ok:reason='CG residual/curvature'
        if not try_cg or reason:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                try:
                    factor=linalg.cho_factor(M,check_finite=False)
                    dy=linalg.cho_solve(factor,h,check_finite=False)
                    for _ in range(2):dy+=linalg.cho_solve(factor,h-M@dy,check_finite=False)
                except linalg.LinAlgError:dy=np.zeros(m);reason=reason or 'normal factorization'
        ds=rd-A.T@dy;dx=(rc-x*ds)/s
        nr=float(np.linalg.norm(A@dx-rp,np.inf))
        dual_nr=float(np.linalg.norm(A.T@dy+ds-rd,np.inf))
        complement_nr=float(np.linalg.norm(s*dx+x*ds-rc,np.inf))
        if max(nr,dual_nr,complement_nr)>2e-11 or not np.isfinite([nr,dual_nr,complement_nr]).all():
            reason=reason or ('backsubstitution primal residual' if nr>2e-11 else 'backsubstitution dual/complement residual')
            # Symmetric augmented KKT is more stable near the boundary.
            K=np.block([[-np.diag(s/x),A.T],[A,np.zeros((m,m))]])
            rhs=np.r_[rd-rc/x,rp]
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                delta=linalg.solve(K,rhs,assume_a='sym',check_finite=False)
                for _ in range(2):delta+=linalg.solve(K,rhs-K@delta,assume_a='sym',check_finite=False)
            dx,dy=delta[:n],delta[n:];ds=rd-A.T@dy
        if try_cg and (reason or np.min(x+dx)<=0 or np.min(s+ds)<=0 or neighborhood(x+dx,s+ds)>.250001):
            reason=reason or 'CG positivity/neighborhood'
            fallbacks+=1;fallback_reasons[reason]=fallback_reasons.get(reason,0)+1
            linear_s+=time.perf_counter()-tick
            dx,dy,ds,checks=newton(mu,False)
            checks.update(cg_iterations=cg_count,cg_residual=inner,cg_fallback_reason=reason)
            return dx,dy,ds,checks
        linear_s+=time.perf_counter()-tick
        checks=dict(newton_primal=float(np.linalg.norm(A@dx-rp,np.inf)),
                    newton_dual=float(np.linalg.norm(A.T@dy+ds-rd,np.inf)),
                    newton_complement=float(np.linalg.norm(s*dx+x*ds-rc,np.inf)),
                    cg_iterations=cg_count,cg_residual=inner,direct_correction=reason)
        return dx,dy,ds,checks
    fixed=float(x@s/n);center_steps=0
    for k in range(150):
        err=float(np.linalg.norm(x*s-fixed)/fixed)
        if err<=.20 and neighborhood(x,s)<=.25:break
        dx,dy,ds,checks=newton(fixed)
        alpha=1.
        while alpha>2**-40:
            xx,ss=x+alpha*dx,s+alpha*ds
            if min(xx.min(),ss.min())>0 and np.linalg.norm(xx*ss-fixed)<=(1-.01*alpha)*np.linalg.norm(x*s-fixed):break
            alpha*=.5
        if alpha<=2**-40:return dict(status='centering_failed',elapsed_s=time.perf_counter()-start)
        x+=alpha*dx;y+=alpha*dy;s+=alpha*ds;center_steps+=1
    else:return dict(status='centering_failed',elapsed_s=time.perf_counter()-start)
    initialization.update(center_steps=center_steps,centered_x=x.tolist(),centered_y=y.tolist(),centered_s=s.tolist(),centered_neighborhood=neighborhood(x,s))
    status='iteration_limit'
    for k in range(MAX_ITER+1):
        xo=col*x;yo=row*cost*y;so=cost*s/col;res=residuals(A0,b0,c0,xo,yo,so)
        tau=float(x@s/n);nb=neighborhood(x,s)
        entry=dict(iteration=k,tau=tau,neighborhood=nb,**res)
        if res['gap']<=1e-6 and res['primal_residual']<=1e-6 and res['dual_residual']<=1e-6:
            trace.append(entry);status='optimal';break
        if k==MAX_ITER:trace.append(entry);break
        mu=(1-1/(4*np.sqrt(n)))*tau
        dx,dy,ds,checks=newton(mu,use_cg)
        alpha=1.
        while alpha>2**-35:
            xx,ss=x+alpha*dx,s+alpha*ds
            if min(xx.min(),ss.min())>0 and neighborhood(xx,ss)<=.250001:break
            alpha*=.5
        if alpha<=2**-35:status='neighborhood_failed';trace.append(entry);break
        if alpha<1:protections+=1
        x+=alpha*dx;y+=alpha*dy;s+=alpha*ds
        entry.update(step=alpha,**checks);trace.append(entry)
    xo=col*x;yo=row*cost*y;so=cost*s/col
    return dict(status=status,x=xo.tolist(),y=yo.tolist(),s=so.tolist(),iterations=k,center_steps=center_steps,
                elapsed_s=time.perf_counter()-start,linear_s=linear_s,cg_total_steps=cg_steps,cg_fallbacks=fallbacks,
                fallback_reasons=fallback_reasons,step_protections=protections,initialization=initialization,
                trace=trace,**residuals(A0,b0,c0,xo,yo,so))

def solve(model,method):
    started=time.perf_counter()
    try:
        if method in ('highs_ipm','highs_ds'):return highs(model,method)
        if method=='simplex':return simplex(model)
        if method in ('ipm','cg'):return ipm(model,use_cg=method=='cg')
        raise ValueError(method)
    except (linalg.LinAlgError,FloatingPointError) as error:
        return dict(status='solver_failed',error_type=type(error).__name__,message=str(error),
                    elapsed_s=time.perf_counter()-started)
