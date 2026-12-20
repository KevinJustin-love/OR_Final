"""CSV input validation and ID-preserving standard-form construction."""
from pathlib import Path
import csv, json, math
import numpy as np

INDICATORS = ('tds', 'nitrogen', 'hardness')

class InputError(ValueError):
    def __init__(self, file, record, field, value, message):
        self.evidence = dict(file=file, record=record, field=field, value=value, message=message)
        super().__init__(message)

def read_data(directory):
    directory = Path(directory)
    tables = {}
    specs = {
        'reuse_sources.csv': ('sources', ['source_id'], ['available_m3','base_cost_per_m3',*[f'{q}_mg_l' for q in INDICATORS]]),
        'water_users.csv': ('users', ['user_id'], ['demand_m3','minimum_service_rate',*[f'max_{q}_mg_l' for q in INDICATORS]]),
        'source_user_lanes.csv': ('lanes', ['source_id','user_id'], ['lane_capacity_m3','transfer_cost_per_m3'])}
    for filename,(table,keys,fields) in specs.items():
        with (directory/filename).open(newline='', encoding='utf-8-sig') as f:
            reader=csv.DictReader(f)
            if not set(keys+fields).issubset(reader.fieldnames or []):
                raise InputError(filename,None,'header',reader.fieldnames,'required fields missing')
            rows=list(reader)
        seen=set()
        for i,r in enumerate(rows,2):
            key=tuple(r[k] for k in keys)
            if any(not k for k in key) or key in seen:
                raise InputError(filename,i,'primary_key',key,'empty or duplicate key')
            seen.add(key)
            for field in fields:
                try: value=float(r[field])
                except (ValueError,TypeError):
                    raise InputError(filename,i,field,r[field],'not a number')
                if not math.isfinite(value) or value<0 or (field=='minimum_service_rate' and value>1):
                    raise InputError(filename,i,field,r[field],'outside valid domain')
                r[field]=value
        tables[table]=rows
    sources={r['source_id'] for r in tables['sources']}
    users={r['user_id'] for r in tables['users']}
    for i,r in enumerate(tables['lanes'],2):
        for field,allowed in [('source_id',sources),('user_id',users)]:
            if r[field] not in allowed:
                raise InputError('source_user_lanes.csv',i,field,r[field],'unknown reference')
    config=json.loads((directory/'config.json').read_text(encoding='utf-8-sig'))
    for k in ('feasibility_tolerance','shortfall_penalty_per_m3'):
        v=config.get(k)
        if not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 or (k=='feasibility_tolerance' and v==0):
            raise InputError('config.json',None,k,v,'invalid configuration')
    tables['config']=config
    return tables

def structural_infeasibility(data):
    incoming={r['user_id'] for r in data['lanes'] if r['lane_capacity_m3']>0}
    for u in data['users']:
        minimum=u['demand_m3']*u['minimum_service_rate']
        if minimum>0 and u['user_id'] not in incoming:
            return dict(user_id=u['user_id'],incoming_lanes=0,maximum_supply_m3=0,minimum_supply_m3=minimum,
                        contradiction=f"0 >= {minimum:.12g} is false")
    return None

def build_model(data):
    variables=[]; rows=[]
    def var(id,kind,cost=0,source_id=None,user_id=None):
        variables.append(dict(id=id,kind=kind,source_id=source_id,user_id=user_id,cost=cost));return id
    sources={s['source_id']:s for s in data['sources']}
    flows={}
    for lane in data['lanes']:
        s,u=lane['source_id'],lane['user_id']
        flows[s,u]=var(f'flow:{s}:{u}','flow',sources[s]['base_cost_per_m3']+lane['transfer_cost_per_m3'],s,u)
    shorts={u['user_id']:var('shortfall:'+u['user_id'],'shortfall',data['config']['shortfall_penalty_per_m3'],user_id=u['user_id']) for u in data['users']}
    def row(id,kind,coef,rhs,source_id=None,user_id=None,indicator=None,slack=True):
        if slack:
            sid=var('slack:'+id,'slack_'+kind,source_id=source_id,user_id=user_id)
            coef[sid]=1.
        rows.append(dict(id=id,kind=kind,source_id=source_id,user_id=user_id,indicator=indicator,rhs=float(rhs),coefficients=coef))
    for s in data['sources']:
        sid=s['source_id'];row('source_cap:'+sid,'source_cap',{v:1. for (i,j),v in flows.items() if i==sid},s['available_m3'],source_id=sid)
    for lane in data['lanes']:
        s,u=lane['source_id'],lane['user_id'];row(f'lane_cap:{s}:{u}','lane_cap',{flows[s,u]:1.},lane['lane_capacity_m3'],s,u)
    for u in data['users']:
        uid=u['user_id'];coef={v:1. for (s,j),v in flows.items() if j==uid};coef[shorts[uid]]=1.
        row('balance:'+uid,'balance',coef,u['demand_m3'],user_id=uid,slack=False)
    for u in data['users']:
        uid=u['user_id'];row('minservice:'+uid,'minservice',{shorts[uid]:1.},(1-u['minimum_service_rate'])*u['demand_m3'],user_id=uid)
    for u in data['users']:
        uid=u['user_id']
        for q in INDICATORS:
            coef={v:sources[s][q+'_mg_l']-u['max_'+q+'_mg_l'] for (s,j),v in flows.items() if j==uid}
            row(f'quality:{uid}:{q}','quality',coef,0,user_id=uid,indicator=q)
    return dict(objective_sense='min',variables=variables,constraints=rows)

def matrices(model):
    if model['objective_sense']!='min': raise ValueError('only minimization supported')
    vs=model['variables'];rs=model['constraints'];idx={v['id']:i for i,v in enumerate(vs)}
    if len(idx)!=len(vs) or len({r['id'] for r in rs})!=len(rs): raise ValueError('duplicate model IDs')
    A=np.zeros((len(rs),len(vs)))
    for i,r in enumerate(rs):
        for k,v in r['coefficients'].items(): A[i,idx[k]]=v
    b=np.array([r['rhs'] for r in rs],float);c=np.array([v['cost'] for v in vs],float)
    if not all(np.isfinite(a).all() for a in (A,b,c)): raise ValueError('nonfinite model')
    return A,b,c

def scaled(A,b,c):
    row=1/np.maximum(1,np.maximum(np.max(np.abs(A),axis=1),np.abs(b)))
    ar=row[:,None]*A
    col=1/np.maximum(np.max(np.abs(ar),axis=0),1e-12)
    return ar*col[None,:],row*b,col*c/10000,row,col,10000.

def write_json(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')

def export_solution(path,model,x):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['row_type','source_id','user_id','value'])
        for v,value in zip(model['variables'],x):
            if v['kind'] in ('flow','shortfall'):
                w.writerow([v['kind'],v.get('source_id') or '',v['user_id'],format(float(value),'.17g')])
