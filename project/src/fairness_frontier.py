"""Case B: sample the minimum cost at progressively looser individual shortfall caps."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from fairness_study import CASE, ROOT, run_study, solve, verify_plan
from model import build_model, matrices, read_data
from verification import OBJECTIVE_TOLERANCE, costs_match


def trace_frontier(directory):
    endpoints = run_study(directory)
    data = read_data(CASE)
    model = build_model(data)
    matrix, rhs, cost = matrices(model)
    users = {u['user_id']: u['demand_m3'] for u in data['users']}
    short = {j: users[v['user_id']] for j, v in enumerate(model['variables'])
             if v['kind'] == 'shortfall'}
    total = endpoints['minimum_total_shortfall_m3']
    fixed = np.vstack((matrix, [float(j in short) for j in range(len(cost))]))
    rhs = np.r_[rhs, total]
    lower = endpoints['minimum_worst_shortfall_rate']
    upper = endpoints['baseline']['worst_shortfall_rate']
    # Include both LP endpoints and each interior tenth of a percentage point.
    caps = [lower] + [i / 1000 for i in range(1, 1001) if lower + 1e-10 < i/1000 < upper - 1e-10]
    if upper > lower + 1e-10:
        caps.append(upper)
    tol = data['config']['feasibility_tolerance']
    rows = []
    for cap in caps:
        bounds = [(0, cap * short[j] if j in short else None) for j in range(len(cost))]
        result, residual = solve(f'cap={cap}', cost, fixed, rhs, bounds=bounds)
        plan = verify_plan(directory / 'trial.csv', model, result, residual)
        if abs(plan['total_shortfall_m3'] - total) > tol or any(
                u['shortfall_m3'] > cap * u['demand_m3'] + tol for u in plan['users']):
            raise RuntimeError(f'Unverified shortfall constraint at cap={cap}')
        if rows and plan['cost_total'] > rows[-1]['cost_total'] + OBJECTIVE_TOLERANCE:
            raise RuntimeError('Relaxing an upper bound increased the optimum')
        rows.append(dict(cap=cap, worst_rate=plan['worst_shortfall_rate'],
                         total_shortfall_m3=plan['total_shortfall_m3'], cost_total=plan['cost_total'],
                         extra_cost=plan['cost_total']-endpoints['baseline']['cost_total'],
                         max_water_violation_m3=plan['max_water_violation_m3'],
                         max_quality_violation_mg_l=plan['max_quality_violation_mg_l'],
                         max_equality_residual=residual, verified=plan['business_verification_passed'],
                         **{u['user_id']+'_m3': u['shortfall_m3'] for u in plan['users']}))
    for i, key in [(0, 'balanced'), (-1, 'baseline')]:
        if not costs_match(rows[i]['cost_total'], endpoints[key]['cost_total']):
            raise RuntimeError(f'Frontier does not recover the {key} endpoint')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/fairness_frontier.csv')
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        rows = trace_frontier(Path(tmp))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print(f'{len(rows)} verified caps, from {rows[0]["cap"]:.6%} to {rows[-1]["cap"]:.2%}')


if __name__ == '__main__':
    main()
