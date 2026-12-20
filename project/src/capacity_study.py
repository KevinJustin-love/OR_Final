"""Compute the minimum-service and full-demand capacity thresholds for case A."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
from scipy import __version__ as scipy_version
from scipy.optimize import linprog

from model import build_model, export_solution, matrices, read_data, write_json
from verification import LP_TOLERANCE, verify


ROOT = Path(__file__).resolve().parents[1]
INPUT_FILES = (
    "reuse_sources.csv", "source_user_lanes.csv", "water_users.csv", "config.json",
)
METHOD = "highs-ds"
OPTIONS = {"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9}
BOUNDARY_STEP = 1e-4
SCENARIO_B_RATIO = 0.75


def require_optimal(result, context):
    if result.status != 0:
        raise RuntimeError(f"{context}: HiGHS status {result.status}: {result.message}")


def check_equalities(matrix, vector, rhs):
    residual = float(np.max(np.abs(matrix @ vector - rhs)))
    if not residual <= LP_TOLERANCE:
        raise RuntimeError(f"Equality residual {residual} exceeds {LP_TOLERANCE}")
    return residual


def verify_candidate(directory, model, sources, capacity_ratio, vector):
    with (directory / INPUT_FILES[0]).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(sources[0]))
        writer.writeheader()
        for source in sources:
            writer.writerow({**source, "available_m3": float(source["available_m3"]) * capacity_ratio})
    candidate = directory / "candidate.csv"
    export_solution(candidate, model, vector)
    checked = verify(directory, candidate)
    if not checked["passed"]:
        raise RuntimeError(f"Independent business verification failed at q={capacity_ratio}")
    return {
        "recomputed_shortfall_m3": checked["total_shortfall_m3"],
        "max_water_violation_m3": checked["max_water_violation_m3"],
        "max_quality_violation_mg_l": checked["max_quality_violation_mg_l"],
    }


def check_scenario_b(data, minimum_shortfall):
    scenario_b = read_data(ROOT / "test_cases/B")
    if any(scenario_b[name] != data[name] for name in ("users", "lanes", "config")):
        raise RuntimeError("Case B user, lane, or configuration data differ from case A")
    b_sources = {source["source_id"]: source for source in scenario_b["sources"]}
    if b_sources.keys() != {source["source_id"] for source in data["sources"]}:
        raise RuntimeError("Cases A and B have different water sources")
    tolerance = data["config"]["feasibility_tolerance"]
    for source in data["sources"]:
        actual = dict(b_sources[source["source_id"]])
        actual_capacity = actual["available_m3"]
        actual["available_m3"] = source["available_m3"]
        expected_capacity = SCENARIO_B_RATIO * source["available_m3"]
        if actual != source or abs(actual_capacity - expected_capacity) > tolerance:
            raise RuntimeError(f"Case B source {source['source_id']} is not a proportional reduction")

    archived_path = ROOT / "outputs/B/verification.json"
    archived_bytes = archived_path.read_bytes()
    archived = json.loads(archived_bytes)["highs_ds"]
    recorded_shortfall = archived["total_shortfall_m3"]
    if (
        not archived["passed"] or minimum_shortfall is None
        or not abs(minimum_shortfall - recorded_shortfall) <= tolerance
    ):
        raise RuntimeError("Minimum shortfall at q=0.75 differs from verified case B")
    return {
        "capacity_ratio": SCENARIO_B_RATIO,
        "matches_case_a_except_scaled_source_capacities": True,
        "minimum_shortfall_m3": minimum_shortfall,
        "archived_shortfall_m3": recorded_shortfall,
        "archived_verification": archived_path.relative_to(ROOT).as_posix(),
        "archived_method": "highs_ds",
        "archived_verification_sha256": hashlib.sha256(archived_bytes).hexdigest(),
        "absolute_difference_m3": abs(minimum_shortfall - recorded_shortfall),
        "tolerance_m3": tolerance,
    }


def run_study(directory):
    data_dir = ROOT / "data"
    data = read_data(data_dir)
    model = build_model(data)
    matrix, rhs, _ = matrices(model)
    source_rows = np.array([row["kind"] == "source_cap" for row in model["constraints"]])
    shortfall_columns = np.array([entry["kind"] == "shortfall" for entry in model["variables"]])
    capacity_rhs = np.where(source_rows, rhs, 0.0)
    fixed_rhs = np.where(source_rows, 0.0, rhs)
    tolerance = data["config"]["feasibility_tolerance"]

    for filename in INPUT_FILES[1:]:
        copyfile(data_dir / filename, directory / filename)
    with (data_dir / INPUT_FILES[0]).open(encoding="utf-8-sig", newline="") as stream:
        sources = list(csv.DictReader(stream))

    # x_source + slack = q * capacity. Move the q term to the left.
    threshold_matrix = np.column_stack((matrix, -capacity_rhs))
    threshold_objective = np.r_[np.zeros(matrix.shape[1]), 1.0]
    thresholds = {}
    threshold_certificates = {}
    for name, zero_shortfall in (("minimum_service", False), ("all_demand", True)):
        bounds = [(0, 0) if zero_shortfall and is_shortfall else (0, None)
                  for is_shortfall in shortfall_columns] + [(0, 1)]
        result = linprog(
            threshold_objective, A_eq=threshold_matrix, b_eq=fixed_rhs,
            bounds=bounds, method=METHOD, options=OPTIONS,
        )
        require_optimal(result, name)
        ratio = float(result.x[-1])
        checked = verify_candidate(directory, model, sources, ratio, result.x[:-1])
        if zero_shortfall and abs(checked["recomputed_shortfall_m3"]) > tolerance:
            raise RuntimeError("The full-demand threshold solution has nonzero shortfall")
        thresholds[name] = ratio
        threshold_certificates[name] = {
            "max_equality_residual": check_equalities(threshold_matrix, result.x, fixed_rhs),
            "business_verification": checked,
        }

    boundary_ratios = {
        name: {"below": ratio - BOUNDARY_STEP, "at": ratio, "above": ratio + BOUNDARY_STEP}
        for name, ratio in thresholds.items()
    }
    ratios = {point / 100 for point in range(65, 101)}
    ratios.update(ratio for points in boundary_ratios.values() for ratio in points.values())
    samples = {}
    for ratio in sorted(ratios):
        scaled_rhs = fixed_rhs + ratio * capacity_rhs
        result = linprog(
            shortfall_columns.astype(float), A_eq=matrix, b_eq=scaled_rhs,
            bounds=(0, None), method=METHOD, options=OPTIONS,
        )
        sample = {"capacity_ratio": ratio, "status": "infeasible", "minimum_shortfall_m3": None}
        if result.status != 2:
            require_optimal(result, f"minimum shortfall at q={ratio}")
            checked = verify_candidate(directory, model, sources, ratio, result.x)
            if abs(checked["recomputed_shortfall_m3"] - result.fun) > tolerance:
                raise RuntimeError(f"CSV shortfall and LP objective differ at q={ratio}")
            sample.update(
                status="optimal",
                minimum_shortfall_m3=max(0.0, float(result.fun)),
                max_equality_residual=check_equalities(matrix, result.x, scaled_rhs),
                business_verification=checked,
            )
        samples[ratio] = sample

    boundary_checks = {
        name: {side: samples[ratio] for side, ratio in ratios.items()}
        for name, ratios in boundary_ratios.items()
    }
    lower = boundary_checks["minimum_service"]
    upper = boundary_checks["all_demand"]
    if (
        lower["below"]["status"] != "infeasible"
        or any(lower[side]["status"] != "optimal" for side in ("at", "above"))
        or any(upper[side]["status"] != "optimal" for side in upper)
        or upper["below"]["minimum_shortfall_m3"] <= tolerance
        or any(upper[side]["minimum_shortfall_m3"] > tolerance for side in ("at", "above"))
    ):
        raise RuntimeError("Capacity samples do not confirm the two threshold transitions")

    return {
        "method": {
            "solver": f"scipy.optimize.linprog/{METHOD}",
            "scipy_version": scipy_version,
            "solver_options": OPTIONS,
            "scaled_input_field": "reuse_sources.csv:available_m3",
            "threshold_objective": "minimize capacity ratio q in [0, 1]",
            "sample_objective": "minimize sum of user shortfall in m3",
        },
        "input_sha256": {
            f"data/{name}": hashlib.sha256((data_dir / name).read_bytes()).hexdigest()
            for name in INPUT_FILES
        },
        "case_a_totals_m3": {
            "source_capacity": float(np.sum(capacity_rhs)),
            "demand": sum(user["demand_m3"] for user in data["users"]),
            "minimum_service": sum(user["demand_m3"] * user["minimum_service_rate"]
                                   for user in data["users"]),
        },
        "thresholds": thresholds,
        "threshold_certificates": threshold_certificates,
        "boundary_step": BOUNDARY_STEP,
        "boundary_checks": boundary_checks,
        "samples": list(samples.values()),
        "scenario_b_check": check_scenario_b(
            data, samples[SCENARIO_B_RATIO]["minimum_shortfall_m3"],
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/capacity_study.json")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="rewater-capacity-") as temporary:
        study = run_study(Path(temporary))
    write_json(args.output, study)
    print(args.output)


if __name__ == "__main__":
    main()
