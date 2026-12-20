"""Offline acceptance audit of originals, candidate CSVs, solver evidence and real LLM provenance."""
from pathlib import Path,PurePosixPath
import json,hashlib,zipfile
import numpy as np
from model import matrices,write_json
from solvers import residuals
from verification import costs_match,has_optimality_certificate,verify
ROOT=Path(__file__).resolve().parents[1]

def read(p):return json.loads(p.read_text(encoding='utf-8'))

def input_hash(relative, content):
    # Only the teacher's Markdown instructions allow native line endings.
    if relative.endswith('.md'):
        content = content.replace(b'\r\n', b'\n')
    return hashlib.sha256(content).hexdigest()


def audit_inputs(root, require):
    """Use the frozen teacher hashes even when the original ZIP is not distributed."""
    frozen = read(root/'evidence/original_inputs.json')
    expected = frozen['files']
    paths = {p.relative_to(root).as_posix(): p for folder in ('data', 'test_cases')
             for p in (root/folder).rglob('*') if p.is_file() and p.suffix in {'.csv', '.json', '.md'}}
    require(set(paths) == set(expected) and len(paths) == 22, 'teacher input inventory')
    source = root.parent/'工业再生水分配_大作业完整包.zip'
    if source.is_file():
        with zipfile.ZipFile(source) as archive:
            reference = {}
            for info in archive.infolist():
                name = PurePosixPath(*PurePosixPath(info.filename).parts[1:])
                if not info.is_dir() and name.parts[:1] in (('data',), ('test_cases',)):
                    reference[name.as_posix()] = input_hash(name.as_posix(), archive.read(info))
        require(reference == expected, 'frozen hashes match teacher ZIP')
    for relative, path in sorted(paths.items()):
        require(input_hash(relative, path.read_bytes()) == expected[relative], 'unchanged original '+relative)


def main():
    checks=[]
    summary=ROOT/'evidence/acceptance_audit.json'

    def fail(message):
        write_json(summary,dict(passed=False,count=len(checks),checks=checks,error=message))
        raise AssertionError(message)

    def require(condition,name):
        if not condition:fail(name)
        checks.append(name)

    def require_file(path):
        relative=path.relative_to(ROOT).as_posix()
        if not path.is_file():fail(f'Missing required file: {relative}')
        checks.append(f'{relative}: required file exists')

    expected={
        'A': ('passed',('ipm','simplex','highs_ipm','highs_ds','cg')),
        'B': ('passed',('ipm','simplex','highs_ipm','highs_ds')),
        'C': ('passed',('simplex',)),
        'D1': ('invalid_input',()),
        'D2': ('infeasible',()),
        'E': ('repaired',('simplex','highs_ds')),
    }
    for case,(status,methods) in expected.items():
        directory=ROOT/'outputs'/case
        log_path=directory/'run_log.json'
        require_file(log_path)
        log=read(log_path)
        require(log['status']==status,f'{case}: expected workflow status')
        if (directory/'run_report.md').exists():
            require_file(directory/'run_report.md')
        elif (ROOT/'evidence/brief_digests.json').exists():
            digest=read(ROOT/'evidence/brief_digests.json')[case]
            require(len(bytes.fromhex(digest))==32, f'{case}: public archive contains a brief digest only')
        else:
            require_file(directory/'run_report.md')
        require_file(directory/'verification.json')
        if not methods:
            require(not list(directory.rglob('*.csv')),f'{case}: no candidates')
            continue

        repeats=log.get('repeats')
        require(type(repeats) is int and repeats>0,f'{case}: positive repeat count in run log')
        data_dir=ROOT/('data' if case in ('A','E') else 'test_cases/'+case)
        rounds=[directory/'before',directory/'after'] if case=='E' else [directory]
        for d in rounds:
            model_path=d/'model.json'
            require_file(model_path)
            if case=='E':require_file(d/'verification.json')
            A,b,c=matrices(read(model_path))
            should_pass=not(case=='E' and d.name=='before')
            for method in methods:
                p=d/'solver_results'/f'{method}.json'
                require_file(p)
                r=read(p);require(r['status']=='optimal',f'{p.relative_to(ROOT)}: solver optimal')
                require(r.get('repeat_statuses')==['optimal']*repeats,f'{p.relative_to(ROOT)}: all logged repeats were optimal')
                x=np.array(r['x']);y=np.array(r['y']);s=np.array(r['s']);cert=residuals(A,b,c,x,y,s)
                require(has_optimality_certificate(cert),f'{p.relative_to(ROOT)}: original-unit certificate')
                optimum=cert['objective']
                require(costs_match(r.get('objective'),optimum),f'{p.relative_to(ROOT)}: objective matches certified vector')
                repeat_objectives=r.get('repeat_objectives',[])
                require(len(repeat_objectives)==repeats,f'{p.relative_to(ROOT)}: objective recorded for each repeat')
                for i in range(1,repeats+1):
                    name=f'{method}.csv' if i==1 else f'{method}.repeat{i}.csv'
                    candidate=d/'solutions'/name
                    require_file(candidate)
                    v=verify(data_dir,candidate)
                    relative=candidate.relative_to(ROOT).as_posix()
                    require(v['passed']==should_pass,f'{relative}: independent business check')
                    cost=v.get('cost',{}).get('total')
                    if not costs_match(cost,optimum):
                        fail(f'{relative}: CSV cost {cost} differs from certified objective {optimum}')
                    checks.append(f'{relative}: CSV cost matches certified objective')
                    require(costs_match(cost,repeat_objectives[i-1]),f'{relative}: CSV cost matches logged repeat objective')
                    if not should_pass:
                        require(v['checks']['tds']['object']=='u12' and v['checks']['tds']['value']>1,f'{relative}: actual TDS failure')
        if case in ('A','E'):
            require(len(log['llm_calls'])>=1,f'{case}: real model call logged')
            loaded_skills={(entry['skill'].replace('\\','/'),entry['sha256']) for entry in log['skill_loads']}
            for call in log['llm_calls']:
                require(not call.get('reused'),f'{case}: not a synthetic/reused call')
                request=ROOT/call['request'].replace('\\','/');response=ROOT/call['response'].replace('\\','/')
                require_file(request)
                require_file(response)
                req=read(request);resp=read(response)
                if case=='A' and resp.get('output_withheld'):
                    require(bool(resp['response_id']) and resp['response_model']==call['model'] and len(bytes.fromhex(resp['output_sha256']))==32, 'A: public metadata only, output withheld')
                else:
                    require(bool(resp['response_id']) and resp['response_model']==call['model'] and bool(resp['output']),f'{case}: response identity and output')
                skill=req['skill'].replace('\\','/')
                digest=hashlib.sha256(req['skill_text'].encode('utf-8')).hexdigest()
                require(skill==call['skill'].replace('\\','/') and digest==req['skill_sha256']==call['skill_sha256']
                        and (skill,digest) in loaded_skills,f'{case}: archived Skill matches request and run log')
    given=ROOT/'test_cases/E/model.json';before=ROOT/'outputs/E/before/given_model.json'
    require_file(before)
    require(given.read_bytes()==before.read_bytes(),'E: original model byte preservation')
    original=read(given);fixed=read(ROOT/'outputs/E/after/model.json')
    require(original['variables']==fixed['variables'],'E: variables and objective unchanged')
    changed=[]
    for a,b in zip(original['constraints'],fixed['constraints']):
        if a!=b:changed.append(a['id'])
    require(changed==['quality:u12:tds'],'E: only evidence-supported row changed')
    diagnosis_path=ROOT/'outputs/E/diagnosis.json'
    require_file(diagnosis_path)
    require_file(ROOT/'outputs/E/diagnosis_evidence.json')
    diagnosis=read(diagnosis_path)
    require(len(diagnosis['patches'])==7,'E: seven supported coefficient changes')
    for m in ('ipm','cg'):
        r=read(ROOT/f'outputs/A/solver_results/{m}.json')
        require(max(x['neighborhood'] for x in r['trace'])<=.250001,f'A/{m}: neighborhood every iteration')
        require(min(x['min_x'] for x in r['trace'])>0 and min(x['min_s'] for x in r['trace'])>0,f'A/{m}: strict positivity every iteration')
        for key in ('newton_primal','newton_dual','newton_complement'):
            require(max(t.get(key,0) for t in r['trace'])<=2e-11,f'A/{m}: {key} checked')
    ipm=read(ROOT/'outputs/A/solver_results/ipm.json');cg=read(ROOT/'outputs/A/solver_results/cg.json')
    require(ipm['initialization']==cg['initialization'] or all(ipm['initialization'][k]==cg['initialization'][k] for k in ('centered_x','centered_y','centered_s')),'A: direct and CG identical start')
    require_file(ROOT/'evidence/original_inputs.json')
    audit_inputs(ROOT,require)
    # No known key patterns in authored text/logs. Also compare against local configured key without printing it.
    forbidden=[]
    try:
        import tomllib
        cfg=tomllib.loads((Path.home()/'.codex-cliproxy/config.toml').read_text(encoding='utf-8-sig'))
        for p in cfg.get('model_providers',{}).values():
            if p.get('experimental_bearer_token'):forbidden.append(p['experimental_bearer_token'].encode())
    except FileNotFoundError:pass
    for folder in ['src','skills','outputs','evidence','docs']:
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and p.suffix in ('.py','.json','.md','.txt','.tex'):
                require(not any(secret in p.read_bytes() for secret in forbidden),f'no credentials: {p.relative_to(ROOT)}')
    write_json(summary,dict(passed=True,count=len(checks),checks=checks))
    print(f'PASS: {len(checks)} artifact acceptance checks')
if __name__=='__main__':main()
