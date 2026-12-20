"""Reconstruct the eight published perturbations. No historical LLM calls are replayed."""
from pathlib import Path
from tempfile import TemporaryDirectory

from model import build_model, export_solution, read_data, write_json
from solvers import highs
from verification import costs_match, has_optimality_certificate, verify

ROOT = Path(__file__).resolve().parents[1]
# Fixed cases transcribed from the previous report, including two negative controls.
CASES = [('u08:tds', -30), (None, 0), ('u04:tds', -25), ('u01:hardness', -15),
         ('u12:tds', -40), (None, 0), ('u10:nitrogen', -5), ('u08:tds', 20)]


def compare_rows(data, model):
    sources = {s['source_id']: s for s in data['sources']}
    users = {u['user_id']: u for u in data['users']}
    changed = []
    for row in model['constraints']:
        if row['kind'] != 'quality':
            continue
        uid, q = row['user_id'], row['indicator']
        for lane in data['lanes']:
            if lane['user_id'] != uid:
                continue
            sid = lane['source_id']
            expected = sources[sid][q+'_mg_l'] - users[uid]['max_'+q+'_mg_l']
            if abs(row['coefficients'].get(f'flow:{sid}:{uid}', 0) - expected) > 1e-9:
                changed.append(row['id'])
                break
    return changed


def replay():
    data = read_data(ROOT/'data')
    base = highs(build_model(data), 'highs_ds')
    if not has_optimality_certificate(base):
        raise RuntimeError('No reference optimum')
    results = []
    with TemporaryDirectory() as directory:
        candidate = Path(directory)/'candidate.csv'
        for number, (name, shift) in enumerate(CASES, 1):
            model = build_model(data)
            if name:
                row = next(r for r in model['constraints'] if r['id'] == 'quality:'+name)
                for v in row['coefficients']:
                    if v.startswith('flow:'):
                        row['coefficients'][v] += shift
            result = highs(model, 'highs_ds')
            if result['status'] != 'optimal' or not has_optimality_certificate(result):
                raise RuntimeError(f'No LP certificate for case {number}')
            export_solution(candidate, model, result['x'])
            checked = verify(ROOT/'data', candidate)
            if not costs_match(checked['cost']['total'], result['objective']):
                raise RuntimeError(f'Cost mismatch in case {number}')
            results.append(dict(number=number, injected=name, shift_mg_l=shift,
                                detected_rows=compare_rows(data, model), business_passed=checked['passed'],
                                max_quality_violation_mg_l=checked['max_quality_violation_mg_l'],
                                delta_cost=checked['cost']['total']-base['objective']))
    return results


if __name__ == '__main__':
    write_json(ROOT/'evidence/fault_replay.json', replay())
