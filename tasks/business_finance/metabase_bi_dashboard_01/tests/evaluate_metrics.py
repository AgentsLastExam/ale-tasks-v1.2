"""JSON half of the score: dashboard_metrics.json against the reference metrics.

v1.1's scripts/evaluate_metrics.py, patched. Each of the 11 top-level fields scores
independently with equal weight; a missing key loses its own share. An unreadable file or a
non-object root cannot establish any field.
- Amounts and percentages (total_revenue, average_order_value, conversion_rate, each value of
  revenue_by_category and monthly_revenue, each top-10 lifetime_value) match within an
  absolute 0.01. Full precision is accepted; unrounded_fields is informational.
  v1.1 allowed 0.5% of the value, which accepted an average over all orders (179.08 for
  179.22) and every revenue figure 0.45% too high.
- Counts must be integer-valued JSON numbers. Extra breakdown entries are also typed.
- An overlong customer list loses that field only.
- A top-10 entry that is not an object with a string name and a numeric lifetime_value is
  unmatched; v1.1 raised on it.
- The file is read as UTF-8 with an optional byte-order mark; v1.1 rejected the mark.
Non-finite numbers never match.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

TOLERANCE = 0.01
EPS = 1e-6  # float noise, so that a value one cent off the reference still matches
REQUIRED = [
    "total_revenue",
    "total_completed_orders",
    "average_order_value",
    "revenue_by_category",
    "monthly_revenue",
    "top_10_customers",
    "orders_by_device",
    "orders_by_channel",
    "event_funnel",
    "conversion_rate",
    "unique_purchasing_customers",
]


def _number(value) -> bool:
    return type(value) is int or (isinstance(value, float) and math.isfinite(value))


def _close(actual, expected) -> bool:
    return _number(actual) and expected - TOLERANCE - EPS <= actual <= expected + TOLERANCE + EPS


def _score_scalar_numeric(actual, expected) -> float:
    return 1.0 if _close(actual, expected) else 0.0


def _integer(value) -> bool:
    return type(value) is int or (isinstance(value, float) and value.is_integer())


def _same_int(actual, expected) -> bool:
    return _integer(actual) and actual == expected


def _score_exact_int(actual, expected) -> float:
    return 1.0 if _same_int(actual, expected) else 0.0


def _score_dict_numeric(actual, expected) -> float:
    if not isinstance(actual, dict) or any(not _number(actual[key]) for key in actual.keys() - expected.keys()):
        return 0.0
    return sum(_close(actual.get(k), v) for k, v in expected.items()) / len(expected)


def _score_dict_int(actual, expected) -> float:
    if not isinstance(actual, dict) or any(not _integer(actual[key]) for key in actual.keys() - expected.keys()):
        return 0.0
    return sum(k in actual and _same_int(actual[k], v) for k, v in expected.items()) / len(expected)


def _score_top_customers(actual, expected) -> float:
    if not isinstance(actual, list) or len(actual) > 10:
        return 0.0
    matched = 0
    for ref, entry in zip(expected, actual):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        if entry["name"].strip().lower() == ref["name"].strip().lower() and _close(
            entry.get("lifetime_value"), ref["lifetime_value"]
        ):
            matched += 1
    return matched / len(expected)


SCORERS = {
    "total_revenue": _score_scalar_numeric,
    "total_completed_orders": _score_exact_int,
    "average_order_value": _score_scalar_numeric,
    "revenue_by_category": _score_dict_numeric,
    "monthly_revenue": _score_dict_numeric,
    "top_10_customers": _score_top_customers,
    "orders_by_device": _score_dict_int,
    "orders_by_channel": _score_dict_int,
    "event_funnel": _score_dict_int,
    "conversion_rate": _score_scalar_numeric,
    "unique_purchasing_customers": _score_exact_int,
}


def unrounded_fields(agent: dict) -> list[str]:
    amounts = {key: [agent.get(key)] for key in ("total_revenue", "average_order_value", "conversion_rate")}
    for key in ("monthly_revenue", "revenue_by_category"):
        if isinstance(agent.get(key), dict):
            amounts[key] = list(agent[key].values())
    customers = agent.get("top_10_customers")
    if isinstance(customers, list):
        amounts["top_10_customers"] = [entry.get("lifetime_value") for entry in customers if isinstance(entry, dict)]
    return [key for key, values in amounts.items()
            if any(_number(value) and abs(value - round(value, 2)) > EPS for value in values)]


def _invalid_constant(value):
    raise ValueError(f"invalid JSON number: {value}")


def score_file(path: Path, reference: dict) -> dict:
    """{'score': 0..1, 'details': ...} for the agent's JSON file."""
    if not path.is_file():
        return {"score": 0.0, "details": {"error": "output file not found"}}
    try:
        agent = json.loads(path.read_bytes().decode("utf-8-sig"), parse_constant=_invalid_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return {"score": 0.0, "details": {"error": f"not JSON: {str(exc)[:200]}"}}
    if not isinstance(agent, dict):
        return {"score": 0.0, "details": {"error": "not a JSON object"}}
    missing = [k for k in REQUIRED if k not in agent]
    details = {k: SCORERS[k](agent.get(k), reference[k]) for k in REQUIRED}
    score = sum(details.values()) / len(REQUIRED)
    if missing:
        details["missing_keys"] = missing
    return {"score": score, "details": details,
            "unrounded_fields": unrounded_fields(agent)}
