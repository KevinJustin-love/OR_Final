"""Business checks intentionally do not import the model builder or LP matrices."""
import csv,json,math
from pathlib import Path

LP_TOLERANCE = 1e-6
OBJECTIVE_TOLERANCE = 1e-4


def costs_match(actual, expected):
    return (
        actual is not None and expected is not None
        and math.isfinite(actual) and math.isfinite(expected)
        and math.isclose(actual, expected, rel_tol=0, abs_tol=OBJECTIVE_TOLERANCE)
    )


def has_optimality_certificate(certificate):
    return bool(certificate) and (
        certificate['primal_residual'] <= LP_TOLERANCE
        and certificate['dual_residual'] <= LP_TOLERANCE
        and certificate['min_x'] >= -LP_TOLERANCE
        and certificate['min_s'] >= -LP_TOLERANCE
        and abs(certificate['objective_gap']) <= OBJECTIVE_TOLERANCE
    )


def verify(directory,candidate):
    directory=Path(directory)
    def table(name):
        with (directory/name).open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
    sources={r['source_id']:r for r in table('reuse_sources.csv')}
    users={r['user_id']:r for r in table('water_users.csv')}
    lanes={(r['source_id'],r['user_id']):r for r in table('source_user_lanes.csv')}
    config=json.loads((directory/'config.json').read_text(encoding='utf-8-sig'));tol=config['feasibility_tolerance']
    flow={};short={};errors=[]
    with Path(candidate).open(newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=['row_type','source_id','user_id','value']:errors.append('invalid header')
        for i,r in enumerate(reader,2):
            try:
                typ,s,u,value=r['row_type'],r['source_id'],r['user_id'],float(r['value'])
                if not math.isfinite(value):raise ValueError('nonfinite')
                if typ=='flow':
                    if (s,u) not in lanes or (s,u) in flow:raise ValueError('unknown/forbidden/duplicate lane')
                    flow[s,u]=value
                elif typ=='shortfall':
                    if s!='' or u not in users or u in short:raise ValueError('invalid/duplicate shortfall')
                    short[u]=value
                else:raise ValueError('unknown row_type')
            except (ValueError,KeyError,TypeError) as e:errors.append(f'row {i}: {e}')
    if set(short)!=set(users): errors.append('each user requires exactly one shortfall row')
    if errors:return dict(passed=False,status='invalid_candidate',schema_errors=errors)
    metrics={}
    def record(kind,value,obj,unit):
        value=max(0.,float(value))
        if kind not in metrics or value>metrics[kind]['value']:metrics[kind]=dict(value=value,object=obj,unit=unit)
    for (s,u),v in flow.items():
        record('nonnegativity',-v,f'{s}/{u}','m3')
        record('lane_capacity',v-float(lanes[s,u]['lane_capacity_m3']),f'{s}/{u}','m3')
    base=transfer=0.;source_details=[]
    for s,r in sources.items():
        supplied=sum(v for (sid,u),v in flow.items() if sid==s)
        capacity=float(r['available_m3']);record('source_capacity',supplied-capacity,s,'m3')
        source_details.append(dict(source_id=s,supply_m3=supplied,capacity_m3=capacity,utilization=supplied/capacity if capacity else None))
    for (s,u),v in flow.items():
        base+=v*float(sources[s]['base_cost_per_m3']);transfer+=v*float(lanes[s,u]['transfer_cost_per_m3'])
    details=[]
    for u,r in users.items():
        water=sum(v for (s,uid),v in flow.items() if uid==u);demand=float(r['demand_m3']);minimum=demand*float(r['minimum_service_rate'])
        record('nonnegativity',-short[u],'shortfall/'+u,'m3')
        record('demand_balance',abs(water+short[u]-demand),u,'m3')
        record('minimum_supply',minimum-water,u,'m3')
        item=dict(user_id=u,supply_m3=water,shortfall_m3=short[u],demand_m3=demand,minimum_m3=minimum,satisfaction=water/demand if demand else None,quality={})
        for q in ('tds','nitrogen','hardness'):
            concentration=sum(v*float(sources[s][q+'_mg_l']) for (s,uid),v in flow.items() if uid==u)/water if water>0 else None
            limit=float(r['max_'+q+'_mg_l'])
            item['quality'][q]=dict(actual=concentration,limit=limit)
            record(q,concentration-limit if concentration is not None else 0,u,'mg/L')
        details.append(item)
    penalty=sum(short.values())*config['shortfall_penalty_per_m3']
    cost=dict(withdrawal=base,transfer=transfer,shortfall=penalty,total=base+transfer+penalty)
    wm=max((m['value'] for m in metrics.values() if m['unit']=='m3'),default=0)
    qm=max((m['value'] for m in metrics.values() if m['unit']=='mg/L'),default=0)
    return dict(passed=wm<=tol and qm<=tol,status='feasible' if wm<=tol and qm<=tol else 'verification_failed',
                tolerance=dict(water_m3=tol,concentration_mg_l=tol,objective_absolute=1e-4),checks=metrics,
                max_water_violation_m3=wm,max_quality_violation_mg_l=qm,cost=cost,total_supply_m3=sum(v['supply_m3'] for v in details),
                total_shortfall_m3=sum(short.values()),sources=source_details,users=details)
