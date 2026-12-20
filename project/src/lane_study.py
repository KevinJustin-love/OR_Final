"""Remove each lane from case A independently and certify the reoptimized result."""
import argparse
import csv
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from model import read_data
from sensitivity_study import evaluate
from verification import OBJECTIVE_TOLERANCE, costs_match, verify

ROOT = Path(__file__).resolve().parents[1]
LANES = 'source_user_lanes.csv'


def flow_map(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return {(r['source_id'], r['user_id']): float(r['value'])
                for r in csv.DictReader(stream) if r['row_type'] == 'flow'}


def run_study(directory):
    source = ROOT / 'data'
    case_c = ROOT / 'test_cases/C'
    raw = read_data(source)
    c_data = read_data(case_c)
    removed = [lane for lane in raw['lanes'] if lane not in c_data['lanes']]
    if len(removed) != 1 or {**raw, 'lanes': [r for r in raw['lanes'] if r != removed[0]]} != c_data:
        raise ValueError('Case C must differ from A by exactly one deleted lane')
    candidate = directory / 'candidate.csv'
    baseline, _ = evaluate(source, candidate, 'A')
    base_cost = baseline['business_verification']['cost']['total']
    original = flow_map(candidate)
    for case, data, method in [('A', source, 'highs_ds'), ('C', case_c, 'simplex')]:
        recorded = verify(data, ROOT / f'outputs/{case}/solutions/{method}.csv')
        if not recorded['passed']:
            raise ValueError(f'Invalid reference CSV for {case}')
        if case == 'A' and not costs_match(base_cost, recorded['cost']['total']):
            raise ValueError('Case A differs from the archived solution')
        if case == 'C':
            c_cost = recorded['cost']['total']

    for name in ('reuse_sources.csv', 'water_users.csv', 'config.json'):
        copyfile(source / name, directory / name)
    with (source / LANES).open(encoding='utf-8-sig', newline='') as stream:
        lanes = list(csv.DictReader(stream))
    rows = []
    for index, lane in enumerate(lanes):
        # Always start from the full list. The verifier also sees the reduced CSV.
        with (directory / LANES).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(lane))
            writer.writeheader()
            writer.writerows(lanes[:index] + lanes[index+1:])
        s, u = lane['source_id'], lane['user_id']
        result, _ = evaluate(directory, candidate, f'{s}/{u}')
        checked = result['business_verification']
        cost = checked['cost']
        delta = cost['total'] - base_cost
        if delta < -OBJECTIVE_TOLERANCE or (s, u) in flow_map(candidate):
            raise RuntimeError(f'Inconsistent lane deletion: {s}/{u}')
        is_c = raw['lanes'][index] == removed[0]
        if is_c and not costs_match(cost['total'], c_cost):
            raise RuntimeError('Case C did not match the teaching simplex result')
        cert = result['lp_certificate']
        rows.append(dict(source_id=s, user_id=u, case_c=int(is_c),
                         base_flow_m3=original.get((s, u), 0.0), base_cost=base_cost,
                         **cost, delta_cost=delta, shortfall_m3=checked['total_shortfall_m3'],
                         max_water_violation_m3=checked['max_water_violation_m3'],
                         max_quality_violation_mg_l=checked['max_quality_violation_mg_l'],
                         primal_residual=cert['primal_residual'], dual_residual=cert['dual_residual'],
                         objective_gap=cert['objective_gap'], verified=checked['passed']))
    return sorted(rows, key=lambda r: (-round(r['delta_cost'], 8), r['source_id'], r['user_id']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/lane_outages.csv')
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        rows = run_study(Path(tmp))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} outages verified, {sum(r['delta_cost'] > OBJECTIVE_TOLERANCE for r in rows)} cost increases")


if __name__ == '__main__':
    main()
