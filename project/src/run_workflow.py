#!/usr/bin/env python3
"""Unified deterministic orchestration plus actual skill-conditioned LLM calls."""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import argparse,sys,json,time,hashlib,platform,copy,statistics
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import scipy
from model import read_data,build_model,matrices,export_solution,write_json,InputError,structural_infeasibility
from solvers import solve,residuals
from verification import costs_match,has_optimality_certificate,verify
import llm
from briefs import make_brief
ROOT=Path(__file__).resolve().parents[1]

def environment():
    try:
        from scipy.optimize._highspy._core import HIGHS_VERSION_MAJOR,HIGHS_VERSION_MINOR,HIGHS_VERSION_PATCH
        hv=f'{HIGHS_VERSION_MAJOR}.{HIGHS_VERSION_MINOR}.{HIGHS_VERSION_PATCH}'
    except ImportError:hv='unavailable'
    return dict(python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,highs=hv,
                machine=platform.machine(),platform=platform.platform(),processor=platform.processor(),threads=1,
                timer='time.perf_counter',timing_unit='s',timing_scope='model receipt through preprocessing, initialization and solve; verification excluded')

def load_skill(name,log):
    p=ROOT/'skills'/name/'SKILL.md';body=p.read_text(encoding='utf-8')
    log['skill_loads'].append(dict(skill=p.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(body.encode('utf-8')).hexdigest(),
                                   time_utc=datetime.now(timezone.utc).isoformat()))
    return body

def run_methods(model,data_dir,directory,methods,repeats,log):
    directory.mkdir(parents=True,exist_ok=True)
    write_json(directory/'model.json',model)
    results={};checks={};A,b,c=matrices(model)
    for method in methods:
        repeated=[solve(model,method) for _ in range(repeats)]
        result=repeated[0]
        result['timing_samples_s']=[r['elapsed_s'] for r in repeated]
        result['timing_median_s']=statistics.median(result['timing_samples_s'])
        result['repeat_statuses']=[r['status'] for r in repeated]
        result['repeat_objectives']=[r.get('objective') for r in repeated]
        # Every returned candidate, including timing repeats, uses the same independent checker.
        repeat_checks=[]
        tick=time.perf_counter()
        for i,r in enumerate(repeated):
            if 'x' in r:
                path=directory/'solutions'/(method+'.csv' if i==0 else f'{method}.repeat{i+1}.csv')
                export_solution(path,model,r['x'])
                check=verify(data_dir,path)
                check['solver_status']=r['status']
                check['lp']=residuals(A,b,c,np.array(r['x']),np.array(r['y']),np.array(r['s']))
                if 'cost' in check:
                    cost=check['cost']['total']
                    objective=check['lp']['objective']
                    recorded=r.get('objective')
                    check['candidate_objective_matches']=costs_match(cost,objective) and costs_match(cost,recorded)
                    if not check['candidate_objective_matches']:
                        check['passed']=False
                        check['status']='verification_failed'
                repeat_checks.append(check)
            else:repeat_checks.append(dict(passed=False,status=r['status'],solver_status=r['status']))
        check=repeat_checks[0]
        check['repeat_checks']=[dict(passed=v['passed'],status=v['status'],
                                    candidate_objective_matches=v.get('candidate_objective_matches')) for v in repeat_checks]
        check['verification_s']=time.perf_counter()-tick
        result_path=directory/'solver_results'/f'{method}.json';write_json(result_path,result)
        results[method]=result;checks[method]=check
        print(f"{directory.relative_to(ROOT)} {method}: {result['status']}, objective={result.get('objective')}, {result['timing_median_s']:.4f}s",flush=True)
    reference=None
    for method in ('highs_ds','highs_ipm'):
        reference_check=checks.get(method,{})
        if reference_check.get('solver_status')=='optimal' and has_optimality_certificate(reference_check.get('lp')):
            reference=reference_check['lp']['objective']
            break
    for check in checks.values():
        if 'cost' not in check:continue
        cost=check['cost']['total']
        diff=abs(cost-reference) if reference is not None else None
        check['same_model_highs_objective']=reference;check['objective_absolute_difference']=diff
        valid_dual=has_optimality_certificate(check.get('lp'))
        matches_reference=costs_match(cost,reference)
        check['optimality']=dict(dual_certificate_passed=valid_dual,same_model_objective_within_tolerance=matches_reference if reference is not None else None)
        if check['passed']:
            check['status']='optimal' if valid_dual or matches_reference else 'feasible_unproven'
        if any(not v['passed'] for v in check['repeat_checks']):check['passed']=False;check['status']='verification_failed'
    write_json(directory/'verification.json',checks)
    log['rounds'].append(dict(directory=directory.relative_to(ROOT).as_posix(),model=(directory/'model.json').relative_to(ROOT).as_posix(),
                methods={m:{k:v for k,v in r.items() if k not in ('x','y','s','trace','initialization','basis')} for m,r in results.items()},
                verification=(directory/'verification.json').relative_to(ROOT).as_posix()))
    return results,checks

def diagnose_rows(data,model,checks):
    """Recalculate only business rows implicated by actual violations, using raw CSV fields."""
    suspects=set()
    for check in checks.values():
        for kind,item in check.get('checks',{}).items():
            if item['value']<=data['config']['feasibility_tolerance']:continue
            suspects.add((kind,item['object']))
    evidence=[];sources={s['source_id']:s for s in data['sources']};users={u['user_id']:u for u in data['users']}
    for row in model['constraints']:
        kind=row['kind'];uid=row.get('user_id');sid=row.get('source_id');q=row.get('indicator')
        if kind=='quality' and (q,uid) in suspects:
            expected={v['id']:sources[v['source_id']][q+'_mg_l']-users[uid]['max_'+q+'_mg_l'] for v in model['variables'] if v['kind']=='flow' and v['user_id']==uid}
            expected.update({k:v for k,v in row['coefficients'].items() if k.startswith('slack')})
            rhs=0.
        elif kind=='minservice' and ('minimum_supply',uid) in suspects:
            expected={v['id']:1. for v in model['variables'] if v['kind']=='shortfall' and v['user_id']==uid}
            expected.update({k:v for k,v in row['coefficients'].items() if k.startswith('slack')});rhs=(1-users[uid]['minimum_service_rate'])*users[uid]['demand_m3']
        else:continue
        differences=[]
        for var in sorted(set(expected)|set(row['coefficients'])):
            old=row['coefficients'].get(var,0.);new=expected.get(var,0.)
            if abs(old-new)>1e-10:differences.append(dict(row_id=row['id'],field='coefficient',variable_id=var,old=old,new=new))
        if abs(row['rhs']-rhs)>1e-10:differences.append(dict(row_id=row['id'],field='rhs',variable_id=None,old=row['rhs'],new=rhs))
        if differences:evidence.append(dict(row_id=row['id'],kind=kind,user_id=uid,indicator=q,actual_row=row,expected_coefficients=expected,expected_rhs=rhs,differences=differences))
    return evidence

def validate_patch(model,diagnosis,evidence):
    allowed=[d for row in evidence for d in row['differences']]
    patches=diagnosis.get('patches')
    if not patches or len(patches)!=len(allowed):raise ValueError('Patch must exactly cover the supported differences')
    remaining=allowed.copy();fixed=copy.deepcopy(model)
    for patch in patches:
        matches=[a for a in remaining if all(patch.get(k)==a[k] for k in ('row_id','field','variable_id')) and
                 abs(float(patch['old'])-a['old'])<=1e-9 and abs(float(patch['new'])-a['new'])<=1e-9]
        if len(matches)!=1:raise ValueError('Unsupported model modification')
        item=matches[0];remaining.remove(item)
        row=next(r for r in fixed['constraints'] if r['id']==item['row_id'])
        if item['field']=='rhs':row['rhs']=item['new']
        else:row['coefficients'][item['variable_id']]=item['new']
    return fixed

def run_case(case,args):
    tick=time.perf_counter();out=ROOT/'outputs'/case;out.mkdir(parents=True,exist_ok=True)
    log=dict(case=case,started_utc=datetime.now(timezone.utc).isoformat(),command='python src/run_workflow.py '+' '.join(sys.argv[1:]),
        environment=environment(),skill_loads=[],llm_calls=[],rounds=[],status='running',repeats=args.repeats)
    load_skill('water-reuse-workflow',log);load_skill('modeling',log);load_skill('solvers',log);load_skill('verification',log)
    directory=ROOT/('data' if case in ('A','E') else 'test_cases/'+case)
    log['inputs']={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir()) if p.is_file()}
    def finish(status,checks,report=None,diagnosis=None):
        log['status']=status
        if report is None:
            report=make_brief(case,log,checks,diagnosis,ROOT)
        log['workflow_elapsed_s']=time.perf_counter()-tick
        write_json(out/'verification.json',checks);write_json(out/'run_log.json',log);(out/'run_report.md').write_text(report,encoding='utf-8',newline='\n')
        return status
    try:data=read_data(directory)
    except InputError as e:
        check=dict(status='invalid_input',evidence=e.evidence)
        return finish('invalid_input',check)
    evidence=structural_infeasibility(data)
    if evidence:
        check=dict(status='infeasible',evidence=evidence)
        return finish('infeasible',check)
    if case=='E':
        source=ROOT/'test_cases/E/model.json';model=json.loads(source.read_text(encoding='utf-8'))
        before=out/'before';before.mkdir(exist_ok=True)
        # Preserve the teacher's bytes as well as its exact parsed coefficients.
        (before/'given_model.json').write_bytes(source.read_bytes())
        log['inputs'][source.relative_to(ROOT).as_posix()]=hashlib.sha256(source.read_bytes()).hexdigest()
        results,checks=run_methods(model,directory,before,['simplex','highs_ds'],args.repeats,log)
        allchecks={'before':checks}
        if all(v['passed'] for v in checks.values()):
            return finish('unexpected_no_failure',allchecks)
        evidence=diagnose_rows(data,model,checks)
        write_json(out/'diagnosis_evidence.json',evidence)
        if not evidence:return finish('unresolved',allchecks)
        load_skill('verification',log)
        fixed=None
        for attempt in range(1,3):
            prompt=dict(failed_verification=checks,suspect_rows=evidence,
                        files=['outputs/E/before/verification.json','outputs/E/before/model.json','data/'])
            try:
                output,record=llm.call(args,ROOT,out,f'diagnosis_{attempt}','verification',prompt,
                    '按 Skill 诊断实际业务违规，解释为何同 LP 求解成功仍业务失败；输出含 explanation 和 patches 的 JSON。patches 的 row_id/field/variable_id/old/new 必须逐项对应证据中的 differences。')
                log['llm_calls'].append(record);diagnosis=json.loads(output)
                fixed=validate_patch(model,diagnosis,evidence);write_json(out/'diagnosis.json',diagnosis);break
            except Exception as e:
                log.setdefault('diagnostic_errors',[]).append(dict(attempt=attempt,error_type=type(e).__name__,message=str(e)[:400]))
        if fixed is None:return finish('unresolved',allchecks)
        _,after=run_methods(fixed,directory,out/'after',['simplex','highs_ds'],args.repeats,log)
        allchecks['after']=after;status='repaired' if all(v['passed'] for v in after.values()) else 'unresolved'
        return finish(status,allchecks,diagnosis=diagnosis)
    model=build_model(data)
    methods={'A':['ipm','simplex','highs_ipm','highs_ds','cg'],'B':['ipm','simplex','highs_ipm','highs_ds'],'C':['simplex']}[case]
    _,checks=run_methods(model,directory,out,methods,args.repeats,log)
    status='passed' if all(v['passed'] for v in checks.values()) else 'verification_failed'
    if case=='A' and status=='passed':
        load_skill('reporting',log);write_json(out/'run_log.json',log)
        evidence=dict(verification=checks,run_log={k:log[k] for k in ('environment','rounds','skill_loads')},
                      orchestration_note='求解和独立验算已全部完成。本次报告响应返回后，编排器将登记实际调用并结束工作流。')
        try:
            report,record=llm.call(args,ROOT,out,'report','reporting',evidence,'生成场景 A 的中文简报，按 Skill 的三个标题，引用已验算数值，给出水源利用率、关键水质和算法比较。不要输出大段 JSON。')
            log['llm_calls'].append(record)
        except Exception as e:
            log['llm_error']=dict(type=type(e).__name__,message=str(e)[:400]);status='llm_failed'
            report=None
    else:report=None
    return finish(status,checks,report)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',choices=['A','B','C','D1','D2','E','all'],required=True)
    parser.add_argument('--repeats',type=int,default=3);parser.add_argument('--llm-config');parser.add_argument('--local-codex-profile')
    parser.add_argument('--llm-model');parser.add_argument('--reuse-llm',action='store_true');args=parser.parse_args()
    if args.repeats<1:parser.error('--repeats must be positive')
    statuses={case:run_case(case,args) for case in (['A','B','C','D1','D2','E'] if args.case=='all' else [args.case])}
    print(json.dumps(statuses,ensure_ascii=False));return 0 if all(v in ('passed','invalid_input','infeasible','repaired') for v in statuses.values()) else 1
if __name__=='__main__':sys.exit(main())
