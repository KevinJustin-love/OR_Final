"""Reference LPs and independent checks for the three held-out water networks."""

import json
import math
from numbers import Real
from pathlib import Path


TOLERANCE = 1e-7


def load_cases():
    path = Path(__file__).with_name("cases.json")
    cases = json.loads(path.read_text(encoding="utf-8"))
    return {case["id"]: case for case in cases}


def flow_id(lane):
    return f"flow:{lane['source_id']}:{lane['user_id']}"


def reference_model(case):
    """Build inequalities and demand equalities from the source, user and lane data."""
    sources = {source["id"]: source for source in case["sources"]}
    lanes = case["lanes"]
    users = case["users"]
    variable_ids = [flow_id(lane) for lane in lanes]
    variable_ids.extend(f"shortfall:{user['id']}" for user in users)
    columns = {name: i for i, name in enumerate(variable_ids)}
    c = [sources[lane["source_id"]]["unit_cost"] + lane["unit_cost"] for lane in lanes]
    c.extend(case["shortfall_penalty"] for _ in users)
    A_ub, b_ub, A_eq, b_eq = [], [], [], []

    def row(weights):
        coefficients = [0.0] * len(variable_ids)
        for name, weight in weights.items():
            coefficients[columns[name]] = weight
        return coefficients

    for source in sources.values():
        A_ub.append(row({flow_id(lane): 1.0 for lane in lanes if lane["source_id"] == source["id"]}))
        b_ub.append(source["capacity"])
    for lane in lanes:
        A_ub.append(row({flow_id(lane): 1.0}))
        b_ub.append(lane["capacity"])
    for user in users:
        user_id = user["id"]
        inbound = [lane for lane in lanes if lane["user_id"] == user_id]
        demand = user["demand"]
        A_eq.append(row({
            **{flow_id(lane): 1.0 for lane in inbound},
            f"shortfall:{user_id}": 1.0,
        }))
        b_eq.append(demand)
        A_ub.append(row({flow_id(lane): -1.0 for lane in inbound}))
        b_ub.append(-demand * user["min_service_rate"])
        for indicator, limit in user["quality_limits"].items():
            A_ub.append(row({
                flow_id(lane): sources[lane["source_id"]]["quality"][indicator] - limit
                for lane in inbound
            }))
            b_ub.append(0.0)

    return {"variable_ids": variable_ids, "c": c, "A_ub": A_ub, "b_ub": b_ub,
            "A_eq": A_eq, "b_eq": b_eq}


def business_check(case, values):
    """Measure feasibility and cost from actual flows, without consulting an LP."""
    sources = {source["id"]: source for source in case["sources"]}
    lanes = case["lanes"]
    users = case["users"]
    expected = {flow_id(lane) for lane in lanes} | {f"shortfall:{user['id']}" for user in users}
    violations = [f"missing variable {name}" for name in sorted(expected - values.keys())]
    violations.extend(f"unknown variable {name}" for name in sorted(values.keys() - expected))
    amounts = {}
    for name in sorted(expected & values.keys()):
        value = values[name]
        try:
            number = float(value) if isinstance(value, Real) and not isinstance(value, bool) else math.nan
        except OverflowError:
            number = math.nan
        if not math.isfinite(number):
            violations.append(f"non-finite or nonnumeric amount at {name}")
            continue
        if number < -TOLERANCE:
            violations.append(f"negative amount at {name}: {number:g} m3")
        amounts[name] = number
    if amounts.keys() != expected:
        return {"passed": False, "cost": None, "violations": violations}

    for source in sources.values():
        sent = sum(amounts[flow_id(lane)] for lane in lanes if lane["source_id"] == source["id"])
        if sent > source["capacity"] + TOLERANCE:
            violations.append(f"source capacity at {source['id']}: sent {sent:g} m3")

    cost = 0.0
    for lane in lanes:
        name = flow_id(lane)
        volume = amounts[name]
        if volume > lane["capacity"] + TOLERANCE:
            violations.append(f"lane capacity at {name}: sent {volume:g} m3")
        cost += volume * (sources[lane["source_id"]]["unit_cost"] + lane["unit_cost"])

    for user in users:
        user_id = user["id"]
        inbound = [lane for lane in lanes if lane["user_id"] == user_id]
        delivered = sum(amounts[flow_id(lane)] for lane in inbound)
        shortfall = amounts[f"shortfall:{user_id}"]
        demand = user["demand"]
        if abs(delivered + shortfall - demand) > TOLERANCE:
            violations.append(f"demand balance at {user_id}: {delivered:g} + {shortfall:g} != {demand:g} m3")
        minimum = demand * user["min_service_rate"]
        if delivered < minimum - TOLERANCE:
            violations.append(f"minimum service at {user_id}: delivered {delivered:g} < {minimum:g} m3")
        if delivered > 0:
            for indicator, limit in user["quality_limits"].items():
                concentration = sum(
                    (amounts[flow_id(lane)] / delivered) * sources[lane["source_id"]]["quality"][indicator]
                    for lane in inbound
                )
                if concentration > limit + TOLERANCE:
                    violations.append(f"mixed {indicator} at {user_id}: {concentration:g} > {limit:g} mg/L")
        cost += shortfall * case["shortfall_penalty"]

    if not math.isfinite(cost):
        violations.append("non-finite total cost")
        cost = None
    return {"passed": not violations, "cost": cost, "violations": violations}
