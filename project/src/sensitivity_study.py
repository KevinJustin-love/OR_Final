"""Verify the savings from adding one cubic metre at a time to each water source."""

import argparse
import csv
import hashlib
from decimal import Decimal
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from scipy import __version__ as scipy_version

from model import build_model, export_solution, read_data, write_json
from solvers import highs
from verification import costs_match, has_optimality_certificate, verify


ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {'A': ROOT / 'data', 'B': ROOT / 'test_cases/B'}
SOURCE_FILE = 'reuse_sources.csv'
OTHER_FILES = ('water_users.csv', 'source_user_lanes.csv', 'config.json')
CAPACITY_INCREMENT = 1
METHOD = 'highs_ds'
CERTIFICATE_FIELDS = (
    'primal_residual', 'dual_residual', 'min_x', 'min_s', 'objective_gap', 'dual_objective',
)


def evaluate(data_directory, candidate_path, label):
    model = build_model(read_data(data_directory))
    result = highs(model, METHOD)
    if result['status'] != 'optimal' or not has_optimality_certificate(result):
        raise RuntimeError(f"{label}: no optimality certificate ({result['message']})")

    export_solution(candidate_path, model, result['x'])
    checked = verify(data_directory, candidate_path)
    if not checked['passed'] or not costs_match(checked['cost']['total'], result['objective']):
        raise RuntimeError(f'{label}: independent business or cost check failed')

    solution = {
        'solver_status': result['status'],
        'solver_objective': result['objective'],
        'lp_certificate': {name: result[name] for name in CERTIFICATE_FIELDS},
        'business_verification': {
            'passed': checked['passed'],
            'cost': checked['cost'],
            'total_shortfall_m3': checked['total_shortfall_m3'],
            'max_water_violation_m3': checked['max_water_violation_m3'],
            'max_quality_violation_mg_l': checked['max_quality_violation_mg_l'],
        },
    }
    capacity_duals = {
        row['source_id']: dual
        for row, dual in zip(model['constraints'], result['y'], strict=True)
        if row['kind'] == 'source_cap'
    }
    return solution, capacity_duals


def study_scenario(label, source_directory, temporary):
    candidate_path = temporary / 'candidate.csv'
    baseline, capacity_duals = evaluate(source_directory, candidate_path, f'{label}/baseline')
    baseline_cost = baseline['business_verification']['cost']['total']
    with (source_directory / SOURCE_FILE).open(encoding='utf-8-sig', newline='') as stream:
        sources = list(csv.DictReader(stream))
    for filename in OTHER_FILES:
        copyfile(source_directory / filename, temporary / filename)

    perturbations = []
    for index, source in enumerate(sources):
        source_id = source['source_id']
        capacity = Decimal(source['available_m3'])
        expanded = sources.copy()
        expanded[index] = {**source, 'available_m3': str(capacity + CAPACITY_INCREMENT)}
        with (temporary / SOURCE_FILE).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(source))
            writer.writeheader()
            writer.writerows(expanded)

        solution, _ = evaluate(temporary, candidate_path, f'{label}/{source_id}')
        shadow = -capacity_duals[source_id] + 0.0
        observed = baseline_cost - solution['business_verification']['cost']['total']
        perturbations.append({
            'source_id': source_id,
            'capacity_before_m3': float(capacity),
            'added_capacity_m3': CAPACITY_INCREMENT,
            'shadow_value_per_m3': shadow,
            'observed_savings': observed,
            'absolute_prediction_error': abs(shadow * CAPACITY_INCREMENT - observed),
            'solution': solution,
        })

    return {
        'input_sha256': {
            (source_directory / name).relative_to(ROOT).as_posix():
                hashlib.sha256((source_directory / name).read_bytes()).hexdigest()
            for name in (SOURCE_FILE, *OTHER_FILES)
        },
        'baseline': baseline,
        'perturbations': perturbations,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'evidence/sensitivity.json')
    args = parser.parse_args()

    with TemporaryDirectory(prefix='rewater-sensitivity-') as path:
        temporary = Path(path)
        scenarios = {
            name: study_scenario(name, directory, temporary)
            for name, directory in SCENARIOS.items()
        }

    write_json(args.output, {
        'method': {'solver': 'scipy.optimize.linprog/highs-ds', 'scipy_version': scipy_version},
        'scenarios': scenarios,
        'maximum_absolute_prediction_error': max(
            row['absolute_prediction_error']
            for scenario in scenarios.values()
            for row in scenario['perturbations']
        ),
    })
    print(args.output)


if __name__ == '__main__':
    main()
