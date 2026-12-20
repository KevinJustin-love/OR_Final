import sys,tempfile,unittest,csv,json,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import audit_outputs
from model import *
from solvers import solve
from verification import verify
from run_workflow import diagnose_rows,validate_patch
ROOT=Path(__file__).resolve().parents[1]

def tiny(A,b,c):
    return dict(objective_sense='min',variables=[dict(id=f'x{i}',kind='flow',cost=v) for i,v in enumerate(c)],
       constraints=[dict(id=f'r{i}',rhs=rhs,coefficients={f'x{j}':a for j,a in enumerate(row)}) for i,(row,rhs) in enumerate(zip(A,b))])

class Algorithms(unittest.TestCase):
    def test_known_optimum(self):
        records={}
        for method in ('ipm','simplex'):
            r=solve(tiny([[1,1]],[1],[0,1]),method)
            self.assertEqual(r['status'],'optimal');self.assertLess(r['primal_residual'],1e-6);self.assertLess(abs(r['objective']),1e-6)
            records[method]={k:v for k,v in r.items() if k not in ('x','y','s','trace','initialization')}
        write_json(ROOT/'evidence/toy_check.json',dict(problem='min x2; x1+x2=1; x>=0',known_optimum=0,proof='x2>=0 and (1,0) feasible',results=records))
    def test_phase_one_infeasible(self):
        r=solve(tiny([[1],[1]],[1,2],[1]),'simplex');self.assertEqual(r['status'],'infeasible');self.assertGreater(r['phase1_value'],0)
    def test_unbounded(self):
        self.assertEqual(solve(tiny([[1,-1]],[1],[-1,0]),'simplex')['status'],'unbounded')
    def test_redundant_rows(self):
        r=solve(tiny([[1,1],[2,2]],[1,2],[0,1]),'simplex');self.assertEqual(r['status'],'optimal');self.assertAlmostEqual(r['objective'],0,places=6)
    def test_negative_rhs(self):
        r=solve(tiny([[-1,-1]],[-1],[0,1]),'simplex');self.assertEqual(r['status'],'optimal');self.assertLess(r['primal_residual'],1e-6)

class Business(unittest.TestCase):
    def setUp(self):self.data=read_data(ROOT/'data');self.model=build_model(self.data)
    def test_input_errors_and_structural_infeasibility(self):
        with self.assertRaises(InputError) as ctx:read_data(ROOT/'test_cases/D1')
        self.assertEqual(ctx.exception.evidence['field'],'minimum_service_rate')
        self.assertIsNotNone(structural_infeasibility(read_data(ROOT/'test_cases/D2')))
    def test_reference_and_tampered_candidate(self):
        r=solve(self.model,'highs_ds')
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'solution.csv';export_solution(p,self.model,r['x']);self.assertTrue(verify(ROOT/'data',p)['passed'])
            with p.open('a') as f:f.write('flow,src1,u04,10\n')
            self.assertEqual(verify(ROOT/'data',p)['status'],'invalid_candidate')
    def test_zero_supply_is_not_automatically_feasible(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'zero.csv'
            with p.open('w') as f:
                f.write('row_type,source_id,user_id,value\n')
                for u in self.data['users']:f.write(f"shortfall,,{u['user_id']},{u['demand_m3']}\n")
            v=verify(ROOT/'data',p);self.assertFalse(v['passed']);self.assertIsNone(v['users'][0]['quality']['tds']['actual'])
            self.assertGreater(v['checks']['minimum_supply']['value'],0)
    def test_patch_rejects_unsupported_change(self):
        evidence=[dict(differences=[dict(row_id='quality:u01:tds',field='rhs',variable_id=None,old=0,new=1)])]
        with self.assertRaises(ValueError):validate_patch(self.model,dict(patches=[dict(row_id='balance:u01',field='rhs',variable_id=None,old=0,new=1)]),evidence)

class ArtifactAudit(unittest.TestCase):
    def test_teacher_input_hashes_without_original_zip(self):
        from shutil import copytree, copyfile
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)/'submission'
            for name in ('data', 'test_cases'):
                copytree(ROOT/name, project/name)
            (project/'evidence').mkdir()
            copyfile(ROOT/'evidence/original_inputs.json', project/'evidence/original_inputs.json')
            audit_outputs.audit_inputs(project, self.assertTrue)
            original = project/'test_cases/B/config.json'
            original.write_bytes(original.read_bytes()+b' ')
            with self.assertRaisesRegex(AssertionError, 'unchanged original test_cases/B/config.json'):
                audit_outputs.audit_inputs(project, self.assertTrue)
            original.unlink()
            with self.assertRaisesRegex(AssertionError, 'teacher input inventory'):
                audit_outputs.audit_inputs(project, self.assertTrue)

    def test_missing_required_artifacts_fail_the_audit(self):
        missing_paths=(
            'outputs/A/solver_results/ipm.json',
            'outputs/A/solutions/ipm.csv',
            'outputs/A/solutions/ipm.repeat2.csv',
        )
        with tempfile.TemporaryDirectory() as td:
            project=Path(td)
            case=project/'outputs/A'
            (case/'solutions').mkdir(parents=True)
            write_json(case/'run_log.json',dict(status='passed',repeats=2))
            write_json(case/'verification.json',{})
            write_json(case/'model.json',tiny([[1]],[1],[1]))
            write_json(case/'solver_results/ipm.json',dict(status='optimal',objective=1,
                       repeat_statuses=['optimal']*2,repeat_objectives=[1,1],x=[1],y=[1],s=[0]))
            for name in ('ipm.csv','ipm.repeat2.csv'):
                (case/'solutions'/name).touch()
            (case/'run_report.md').touch()

            with patch.object(audit_outputs,'ROOT',project),patch.object(
                audit_outputs,'verify',return_value={'passed':True,'cost':{'total':1}}
            ):
                for relative in missing_paths:
                    with self.subTest(missing=relative):
                        artifact=project/relative
                        backup=artifact.with_suffix('.bak')
                        artifact.rename(backup)
                        try:
                            with self.assertRaises(AssertionError) as rejected:
                                audit_outputs.main()
                            message=f'Missing required file: {relative}'
                            self.assertEqual(str(rejected.exception),message)
                            report=json.loads((project/'evidence/acceptance_audit.json').read_text(encoding='utf-8'))
                            self.assertFalse(report['passed'])
                            self.assertEqual(report['error'],message)
                        finally:
                            backup.rename(artifact)

                with self.subTest('feasible but more expensive candidate'),patch.object(
                    audit_outputs,'verify',side_effect=[{'passed':True,'cost':{'total':1}},
                                                        {'passed':True,'cost':{'total':2}}]
                ):
                    with self.assertRaisesRegex(AssertionError,r'ipm\.repeat2\.csv: CSV cost 2 differs from certified objective 1\.0'):
                        audit_outputs.main()


if __name__=='__main__':unittest.main(verbosity=2)
