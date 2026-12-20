"""Score reservation LP answers against frozen business cases."""

import json
import math

import numpy as np
from scipy.optimize import OptimizeResult, linprog

if __package__:
    from .cases import business_check, reference_model
else:
    from cases import business_check, reference_model


ROW_TOL = 1e-6
BUSINESS_TOL = 1e-5
COST_TOL = 1e-4
MATRIX_FIELDS = {"variable_ids", "c", "A_ub", "b_ub", "A_eq", "b_eq"}
SOLVER_STATUS = {
    0: "optimal",
    1: "iteration_limit",
    2: "infeasible",
    3: "unbounded",
    4: "solver_failed",
}
TRUNCATION_REASONS = {"length", "max_tokens", "max_output_tokens", "token_limit", "truncated"}
INCOMPLETE_REASONS = {"incomplete", "timeout", "error", "content_filter", "cancelled", "failed"}
RUNNER_STOP_STATUSES = {"timeout", "provider_error", "tools_used", "no_answer"}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _answer(raw, stop_reason):
    reason = str(stop_reason or "").lower().split(":")[-1].strip()
    state = "valid"
    if reason in TRUNCATION_REASONS:
        state = "truncated"
    elif reason in RUNNER_STOP_STATUSES:
        state = reason
    elif reason in INCOMPLETE_REASONS:
        state = "incomplete"
    complete = state == "valid"
    result = dict(answer_status=state, answer_complete=complete, format_valid=False, reasons=[])
    if not complete:
        result["reasons"].append(f"response ended with {reason}")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if complete:
            result.update(answer_status="missing", answer_complete=False)
        result["reasons"].append("no answer was returned")
        return None, result
    if isinstance(raw, str):
        try:
            raw = json.loads(raw, object_pairs_hook=_unique_object)
        except ValueError as error:
            _format_error(result, str(error))
            return None, result
    if not isinstance(raw, dict):
        _format_error(result, "answer must be a JSON object")
        return None, result
    return raw, result


def _format_error(result, reason):
    if result["answer_complete"]:
        result["answer_status"] = "invalid_format"
    result["reasons"].append(reason)


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number")
    try:
        value = float(value)
    except OverflowError:
        raise ValueError(f"{field} must be a finite number") from None
    if not math.isfinite(value):
        raise ValueError(f"{field} must be a finite number")
    return value


def _vector(value, size, field):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError(f"{field} must be a list of length {size}")
    return [_number(v, f"{field}[{i}]") for i, v in enumerate(value)]


def _matrix(model):
    if not isinstance(model, dict) or set(model) != MATRIX_FIELDS:
        raise ValueError("matrix must contain exactly variable_ids, c, A_ub, b_ub, A_eq, b_eq")
    ids = model["variable_ids"]
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("variable_ids must be a nonempty list of strings")
    if len(set(ids)) != len(ids):
        raise ValueError("variable_ids contains duplicates")
    size = len(ids)
    parsed = dict(variable_ids=list(ids), c=_vector(model["c"], size, "c"))
    for side in ("ub", "eq"):
        key = f"A_{side}"
        rows = model[key]
        if not isinstance(rows, list):
            raise ValueError(f"{key} must be a list of rows")
        parsed[key] = [_vector(row, size, f"{key}[{i}]") for i, row in enumerate(rows)]
        parsed[f"b_{side}"] = _vector(model[f"b_{side}"], len(rows), f"b_{side}")
    return parsed


def _linear_solve(model, objective):
    try:
        return linprog(
            objective,
            A_ub=model["A_ub"] or None,
            b_ub=model["b_ub"] or None,
            A_eq=model["A_eq"] or None,
            b_eq=model["b_eq"] or None,
            bounds=(0, None),
            method="highs-ds",
        )
    except (ValueError, OverflowError):
        return OptimizeResult(status=4, success=False)


def solve_matrix(model):
    """Solve a valid submitted LP, independently of any reference-case status."""
    model = _matrix(model)
    solution = _linear_solve(model, model["c"])
    if not solution.success:
        return dict(status=SOLVER_STATUS.get(solution.status, "solver_failed"), objective=None, x=None)
    values = dict(zip(model["variable_ids"], map(float, solution.x), strict=True))
    return dict(status="optimal", objective=float(solution.fun), x=values)


def _align(model, ids):
    columns = {name: index for index, name in enumerate(model["variable_ids"])}
    order = [columns[name] for name in ids]
    return dict(
        variable_ids=ids,
        c=[model["c"][i] for i in order],
        A_ub=[[row[i] for i in order] for row in model["A_ub"]],
        b_ub=model["b_ub"],
        A_eq=[[row[i] for i in order] for row in model["A_eq"]],
        b_eq=model["b_eq"],
    )


def _normalized_rows(model, side):
    for row, rhs in zip(model[f"A_{side}"], model[f"b_{side}"], strict=True):
        coeffs = np.array(row)
        scale = max(float(np.max(np.abs(coeffs))), abs(rhs)) or 1.0
        first = next((value for value in coeffs if value != 0), rhs)
        sign = -1 if side == "eq" and first < 0 else 1
        yield coeffs / scale * sign, rhs / scale * sign


def _covers_rows(reference, candidate):
    missing = []
    for side in ("ub", "eq"):
        options = list(_normalized_rows(candidate, side))
        for index, (coeffs, rhs) in enumerate(_normalized_rows(reference, side)):
            if not any(abs(rhs - bound) <= ROW_TOL
                       and np.max(np.abs(coeffs - row)) <= ROW_TOL for row, bound in options):
                missing.append(dict(kind=side, row=index))
    return missing


def _inequalities(model):
    yield from _normalized_rows(model, "ub")
    for row, bound in _normalized_rows(model, "eq"):
        yield row, bound
        yield -row, -bound


def _containment(source, target):
    """Check every target inequality on the source domain, except exact shared rows."""
    shared = {(tuple(row), bound) for row, bound in _inequalities(source)}
    for index, (row, bound) in enumerate(_inequalities(target)):
        if (tuple(row), bound) in shared:
            continue
        result = _linear_solve(source, -row)
        if result.status == 3:
            return False, dict(row=index, reason="violation is unbounded")
        if not result.success:
            return None, dict(row=index, reason=SOLVER_STATUS.get(result.status, "solver_failed"))
        excess = float(-result.fun - bound)
        if excess > ROW_TOL:
            return False, dict(row=index, max_violation=excess)
    return True, None


def _equivalence(reference, candidate):
    zero = [0.0] * len(reference["variable_ids"])
    ref_feasibility = _linear_solve(reference, zero)
    ans_feasibility = _linear_solve(candidate, zero)
    details = {
        "reference_feasibility": SOLVER_STATUS.get(ref_feasibility.status, "solver_failed"),
        "candidate_feasibility": SOLVER_STATUS.get(ans_feasibility.status, "solver_failed"),
    }
    if ref_feasibility.status not in (0, 2) or ans_feasibility.status not in (0, 2):
        return None, details, "could not establish feasibility for both matrices"
    if ref_feasibility.status != ans_feasibility.status:
        return False, details, "only one matrix has a feasible domain"
    if ref_feasibility.status == 2:
        return True, details, None

    for label, source, target in (
        ("reference_contained_in_answer", reference, candidate),
        ("answer_contained_in_reference", candidate, reference),
    ):
        passed, evidence = _containment(source, target)
        details[label] = dict(passed=passed, evidence=evidence)
    contains = [details[key]["passed"] for key in (
        "reference_contained_in_answer", "answer_contained_in_reference"
    )]
    if False in contains:
        return False, details, "the feasible domains differ"
    if None in contains:
        return None, details, "could not establish equality of the feasible domains"

    with np.errstate(over="ignore"):
        objective_difference = np.subtract(candidate["c"], reference["c"])
    if not np.all(np.isfinite(objective_difference)):
        return None, details, "could not compute a finite objective difference"
    if not np.any(objective_difference):
        details["objective_difference_range"] = [0.0, 0.0]
        return True, details, None
    low = _linear_solve(reference, objective_difference)
    high = _linear_solve(reference, -objective_difference)
    if 3 in (low.status, high.status):
        return False, details, "the objective difference is unbounded on the feasible domain"
    if not low.success or not high.success:
        return None, details, "could not verify objective equality on the feasible domain"
    interval = [float(low.fun), float(-high.fun)]
    details["objective_difference_range"] = interval
    if max(map(abs, interval)) > ROW_TOL:
        return False, details, "the objective values differ on the feasible domain"
    return True, details, None


def grade_model(case, raw_text, *, stop_reason=None):
    """Return the matrix and separate strict row coverage from mathematical equivalence."""
    raw, grade = _answer(raw_text, stop_reason)
    grade.update(model=None, strict_row_coverage=None, objective_coefficients_match=None,
                 strict_model_pass=False, mathematically_equivalent=None, passed=False, details={})
    if raw is None:
        return grade
    try:
        candidate = _matrix(raw.get("model", raw))
    except ValueError as error:
        _format_error(grade, str(error))
        return grade
    grade.update(model=candidate, format_valid=True)
    reference = _matrix(reference_model(case))
    if set(candidate["variable_ids"]) != set(reference["variable_ids"]):
        grade.update(strict_row_coverage=False, objective_coefficients_match=False,
                     mathematically_equivalent=False)
        grade["details"]["missing_variable_ids"] = sorted(set(reference["variable_ids"]) - set(candidate["variable_ids"]))
        grade["details"]["unexpected_variable_ids"] = sorted(set(candidate["variable_ids"]) - set(reference["variable_ids"]))
        grade["reasons"].append("the variable IDs differ from the case")
        return grade
    aligned = _align(candidate, reference["variable_ids"])
    missing = _covers_rows(reference, aligned)
    coefficients_match = all(abs(left - right) <= ROW_TOL
                             for left, right in zip(aligned["c"], reference["c"], strict=True))
    equivalent, details, reason = _equivalence(reference, aligned)
    details["missing_reference_rows"] = missing
    strict = grade["answer_complete"] and not missing and coefficients_match and equivalent is True
    grade.update(strict_row_coverage=not missing, objective_coefficients_match=coefficients_match,
                 strict_model_pass=strict, mathematically_equivalent=equivalent, passed=strict, details=details)
    if missing:
        grade["reasons"].append("some required business rows were not present")
    if not coefficients_match:
        grade["reasons"].append("the original objective coefficients were not retained")
    if reason:
        grade["reasons"].append(reason)
    return grade


def _solution(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("status"), str):
        raise ValueError("solution must contain a status")
    status = raw["status"]
    if status not in SOLVER_STATUS.values():
        raise ValueError("unknown solution status")
    if status != "optimal":
        if raw.get("objective") is not None or raw.get("x") is not None:
            raise ValueError("a non-optimal status must not carry a candidate or objective")
        return dict(status=status, objective=None, x=None)
    if not isinstance(raw.get("x"), dict) or not all(isinstance(key, str) for key in raw["x"]):
        raise ValueError("x must map variable IDs to values")
    if raw.get("objective") is None:
        raise ValueError("an optimal solution must report its objective value")
    return dict(status=status, objective=_number(raw.get("objective"), "objective"),
                x={key: _number(value, f"x[{key}]") for key, value in raw["x"].items()})


def _consistent_with_matrix(solution, matrix, solved):
    if solution["status"] != solved["status"]:
        return False
    if solution["status"] != "optimal":
        return True
    values = solution["x"]
    if values.keys() != set(matrix["variable_ids"]):
        return False
    x = np.array([values[key] for key in matrix["variable_ids"]])
    if np.min(x) < -BUSINESS_TOL:
        return False
    if any(row @ x - bound > ROW_TOL for row, bound in _inequalities(matrix)):
        return False
    objective = float(np.dot(matrix["c"], x))
    return max(abs(objective - solution["objective"]), abs(objective - solved["objective"])) <= COST_TOL


def grade_solution(case, solution, *, model=None, stop_reason=None):
    """Score a reported status and vector against business rules and the reference result."""
    reference = case["reference"]
    raw, grade = _answer(solution, stop_reason)
    grade.update(passed=False, solution=None, solution_status=None, reference_status=reference["status"],
                 matrix_status=None, consistent_with_matrix=None, business_check=None,
                 objective_error=None, claimed_objective_error=None)
    if model is not None:
        matrix = _matrix(model)
        solved = solve_matrix(matrix)
        grade["matrix_status"] = solved["status"]
    if raw is None:
        return grade
    try:
        parsed = _solution(raw.get("solution", raw))
    except ValueError as error:
        _format_error(grade, str(error))
        return grade
    grade.update(solution=parsed, solution_status=parsed["status"], format_valid=True)
    if model is not None:
        grade["consistent_with_matrix"] = _consistent_with_matrix(parsed, matrix, solved)
    if parsed["status"] != reference["status"]:
        grade["reasons"].append("reported status differs from the original business case")
        return grade
    if parsed["status"] == "infeasible":
        grade["passed"] = grade["answer_complete"]
        return grade

    expected_ids = set(reference_model(case)["variable_ids"])
    if set(parsed["x"]) != expected_ids:
        grade["reasons"].append("solution vector does not have the case's variable IDs")
        return grade
    check = business_check(case, parsed["x"])
    grade["business_check"] = check
    business_passed = bool(check["passed"])
    if not business_passed:
        grade["reasons"].append("solution violates the original business rules")
    if check["cost"] is None:
        grade["reasons"].append("could not compute the objective from the solution")
        return grade
    cost = float(check["cost"])
    error = abs(cost - float(reference["objective"]))
    claimed_error = abs(parsed["objective"] - cost)
    if not math.isfinite(error) or not math.isfinite(claimed_error):
        grade["reasons"].append("could not compute a finite objective error")
        return grade
    grade.update(objective_error=error, claimed_objective_error=claimed_error)
    if error > COST_TOL:
        grade["reasons"].append("recomputed objective differs from the reference optimum")
    if claimed_error > COST_TOL:
        grade["reasons"].append("reported objective differs from the recomputed objective")
    grade["passed"] = grade["answer_complete"] and business_passed and max(error, claimed_error) <= COST_TOL
    return grade
