"""Recompute the structure and numerical diagnostics from the accompanying CSVs."""
from collections import Counter
from pathlib import Path
import csv, hashlib, json

def grid(root):
    record=json.loads((root/'grid-verification.json').read_bytes())
    assert record['full'] and record['settings']==390096
    assert (record['capacities'],record['penalties'],record['pipe_limits'])==(81,16,301)
    for label,f in [('simplex','simplex.js'),('demo','demo.json')]:
        assert hashlib.sha256((root/f).read_bytes()).hexdigest()==record[label+'_sha256']
    errors=record['largest_absolute_errors']
    assert len(errors)==6 and max(errors.values())<1e-7 and 5.675e-13<=errors['objective']<5.685e-13
    return record

def inspect(root):
    def read(name):
        with (root/(name+'.csv')).open(encoding='utf8',newline='') as f:
            return list(csv.DictReader(f))
    mutations=read('mutations')
    samples=set(range(1,1001))
    assert len(mutations)==6000
    assert {(int(r['sample']),r['row'],r['mutation']) for r in mutations}=={
        (i,'risk'+str(j),k) for i in samples for j in range(1,4) for k in ('omit','reverse')}
    assert all(r['status']=='optimal' for r in mutations)
    counts={}
    for k in ['omit','reverse']:
        rs=[r for r in mutations if r['mutation']==k]
        counts[k]=[sum(int(r['miss_'+c]) for r in rs) for c in ['cost','business','structure']]
    assert counts=={'omit':[1021,1021,0],'reverse':[0,0,0]}
    def pairs(name):
        rows=read(name)
        assert len(rows)==2000 and all(r['passed']=='True' and r['status']=='optimal' for r in rows)
        vals={(int(r['sample']),r['case']):(int(r['fallbacks']),int(r['cg_steps'])) for r in rows}
        assert set(vals)=={(i,c) for i in samples for c in ['open','limited']}
        return vals
    a,b=pairs('control'),pairs('guarded')
    views={}
    for group in ('all','open','limited'):
        keys=sorted(k for k in a if group=='all' or k[1]==group)
        diffs=Counter((a[k][0]>b[k][0])-(a[k][0]<b[k][0]) for k in keys)
        views[group]=dict(n=len(keys),less=diffs[1],same=diffs[0],more=diffs[-1],
            falls=[sum(z[k][0] for k in keys) for z in (a,b)],
            any=[sum(z[k][0]>0 for k in keys) for z in (a,b)],
            steps=[sum(z[k][1] for k in keys) for z in (a,b)])
    assert views['all']==dict(n=2000,less=1991,same=1,more=8,falls=[77129,1993],any=[2000,40],steps=[60682013,61612166])
    return dict(mutations=counts,views=views)

if __name__=='__main__':
    here=Path(__file__).resolve().parent
    print(inspect(here/'diagnostics'))
    print(grid(here/'showcase'))

