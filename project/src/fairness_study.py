"""Compare the cheapest and most even shortfall allocations for case B."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy import __version__ as scipy_version
from scipy.optimize import linprog

from model import build_model, export_solution, matrices, read_data, write_json
from verification import LP_TOLERANCE, costs_match, verify

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / 'test_cases/B'
INPUT_FILES = ('reuse_sources.csv', 'source_user_lanes.csv', 'water_users.csv', 'config.json')
METHOD = 'highs-ds'
OPTIONS = {'primal_feasibility_tolerance': 1e-9, 'dual_feasibility_tolerance': 1e-9}


def solve(label, objective, equality, rhs, **kwargs):
    result = linprog(objective, A_eq=equality, b_eq=rhs, method=METHOD, options=OPTIONS, **kwargs)
    if result.status != 0:
        raise RuntimeError(f'{label}: HiGHS status {result.status}: {result.message}')
    residual = float(np.max(np.abs(equality @ result.x - rhs)))
    if not residual <= LP_TOLERANCE:
        raise RuntimeError(f'{label}: equality residual {residual} exceeds {LP_TOLERANCE}')
    return result, residual


def verify_plan(candidate, model, result, equality_residual):
    export_solution(candidate, model, result.x)
    checked = verify(CASE, candidate)
    if not checked['passed']:
        raise RuntimeError(f'{candidate.stem}: independent business verification failed')
    if not costs_match(checked['cost']['total'], result.fun):
        raise RuntimeError(f'{candidate.stem}: verified cost differs from HiGHS')

    users = [
        {
            'user_id': user['user_id'],
            'demand_m3': user['demand_m3'],
            'shortfall_m3': user['shortfall_m3'],
            'shortfall_rate': user['shortfall_m3'] / user['demand_m3'] if user['demand_m3'] else None,
        }
        for user in checked['users']
    ]
    return {
        'cost_total': checked['cost']['total'],
        'cost_breakdown': checked['cost'],
        'total_shortfall_m3': checked['total_shortfall_m3'],
        'worst_shortfall_rate': max((u['shortfall_rate'] for u in users if u['shortfall_rate'] is not None), default=0.0),
        'users': users,
        'business_verification_passed': checked['passed'],
        'max_water_violation_m3': checked['max_water_violation_m3'],
        'max_quality_violation_mg_l': checked['max_quality_violation_mg_l'],
        'max_equality_residual': equality_residual,
    }


def run_study(directory):
    data = read_data(CASE)
    model = build_model(data)
    matrix, rhs, cost = matrices(model)
    demand_by_user = {user['user_id']: user['demand_m3'] for user in data['users']}
    shortfall = np.array([variable['kind'] == 'shortfall' for variable in model['variables']], dtype=float)
    short_columns = np.flatnonzero(shortfall)
    demands = np.array([demand_by_user[model['variables'][column]['user_id']] for column in short_columns])
    tolerance = data['config']['feasibility_tolerance']

    baseline_result, baseline_residual = solve('minimum cost', cost, matrix, rhs)
    minimum_total, minimum_total_residual = solve('minimum total shortfall', shortfall, matrix, rhs)
    fixed_total_matrix = np.vstack((matrix, shortfall))
    fixed_total_rhs = np.r_[rhs, minimum_total.fun]

    # The added variable t bounds each user's shortfall: z_j <= demand_j * t.
    worst_rate_rows = np.zeros((len(short_columns), len(cost) + 1))
    worst_rate_rows[np.arange(len(short_columns)), short_columns] = 1
    worst_rate_rows[:, -1] = -demands
    minimum_worst, minimum_worst_residual = solve(
        'minimum worst shortfall rate', np.r_[np.zeros_like(cost), 1.0],
        np.column_stack((fixed_total_matrix, np.zeros(fixed_total_matrix.shape[0]))), fixed_total_rhs,
        A_ub=worst_rate_rows, b_ub=np.zeros(len(short_columns)),
    )
    best_worst_rate = float(minimum_worst.fun)
    bounds = [(0, None)] * len(cost)
    for column, demand in zip(short_columns, demands):
        bounds[column] = (0, best_worst_rate * demand)
    balanced_result, balanced_residual = solve(
        'minimum cost at the best worst shortfall rate', cost, fixed_total_matrix, fixed_total_rhs,
        bounds=bounds,
    )

    baseline = verify_plan(directory / 'baseline.csv', model, baseline_result, baseline_residual)
    balanced = verify_plan(directory / 'balanced.csv', model, balanced_result, balanced_residual)
    for plan in (baseline, balanced):
        if abs(plan['total_shortfall_m3'] - minimum_total.fun) > tolerance:
            raise RuntimeError('The plans do not share the minimum total shortfall')
    for user in balanced['users']:
        if user['shortfall_m3'] > best_worst_rate * user['demand_m3'] + tolerance:
            raise RuntimeError(f"{user['user_id']}: verified shortfall exceeds the rate cap")

    total_demand = float(demands.sum())
    total_capacity = sum(source['available_m3'] for source in data['sources'])
    return {
        'case': 'B',
        'method': {
            'solver': f'scipy.optimize.linprog/{METHOD}',
            'scipy_version': scipy_version,
            'solver_options': OPTIONS,
            'balanced_priority': ['minimum total shortfall', 'minimum worst shortfall rate', 'minimum cost'],
        },
        'input_sha256': {
            (CASE / name).relative_to(ROOT).as_posix(): hashlib.sha256((CASE / name).read_bytes()).hexdigest()
            for name in INPUT_FILES
        },
        'demand_total_m3': total_demand,
        'source_capacity_total_m3': total_capacity,
        'minimum_total_shortfall_m3': float(minimum_total.fun),
        'minimum_worst_shortfall_rate': best_worst_rate,
        'lower_bounds': {
            'total_shortfall_m3': max(0.0, total_demand - total_capacity),
            'worst_shortfall_rate_at_the_minimum_total': float(minimum_total.fun) / total_demand if total_demand else 0.0,
        },
        'max_equality_residuals': {
            'minimum_total_shortfall': minimum_total_residual,
            'minimum_worst_shortfall_rate': minimum_worst_residual,
        },
        'baseline': baseline,
        'balanced': balanced,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/fairness_study.json')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='rewater-fairness-') as temporary:
        study = run_study(Path(temporary))
    write_json(args.output, study)
    print(args.output)


if __name__ == '__main__':
    main()
