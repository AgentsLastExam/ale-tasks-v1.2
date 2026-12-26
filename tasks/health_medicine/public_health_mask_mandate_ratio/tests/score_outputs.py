"""Deterministic scorer for public_health_mask_mandate_ratio (v1.1's scripts/score_outputs.py, revised).

v1.1 paid 1/6 for each of six keys, two of them counts read straight off matched_pairs.csv, so
the counts could earn 1/3 without a fit. The counts are now a gate, and the score is the
share of the seven estimates that match: the four ratios and the three 95% intervals (both
bounds). An estimate matches under v1.1's rule: equal to the reference at two decimals and
within 0.001 at three. A null, non-numeric or non-finite estimate fails alone; the file
fails as a whole only when it is not a JSON object with exactly the instructed keys or when a
count is wrong. A count may be written as an integer-valued float (351.0). An integer past
the float range fails like any other non-numeric value, and a file Python's JSON reader refuses
(an integer literal over 4300 digits, nesting too deep) scores 0; neither is a verifier error.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

EPS_ROUND3 = 0.001
INT_KEYS = ("n_pairs", "n_unique_counties")
RATIO_KEYS = ("ratio_week2", "ratio_week4", "ratio_week6", "ratio_avg_6wk")
CI_KEYS = ("ci_week2", "ci_week4", "ci_week6")
KEYS = (*INT_KEYS, *RATIO_KEYS, *CI_KEYS)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except OverflowError:  # an integer past the float range
        return None
    return value if math.isfinite(value) else None


def _count(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None and number == int(number) else None


def _shown(value: Any) -> Any:
    """The submitted value as the report may hold it: JSON has no NaN or infinity."""
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    if isinstance(value, list):
        return [_shown(item) for item in value]
    if isinstance(value, dict):
        return {key: _shown(item) for key, item in value.items()}
    return value


def _matches(actual: float | None, expected: float) -> bool:
    if actual is None:
        return False
    same_r2 = round(actual, 2) == round(expected, 2)
    near_r3 = abs(round(actual, 3) - round(expected, 3)) <= EPS_ROUND3 + 1e-9
    return same_r2 and near_r3


def score_submission(submission: Any, reference: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(submission, dict):
        return {"score": 0.0, "error": "results.json is not a JSON object"}
    if set(submission) != set(KEYS):
        return {
            "score": 0.0,
            "error": "keys differ from the instructed ones",
            "missing": sorted(set(KEYS) - set(submission)),
            "unexpected": sorted(set(submission) - set(KEYS)),
        }
    counts = {key: {"agent": _shown(submission[key]), "reference": reference[key],
                    "match": _count(submission[key]) == reference[key]} for key in INT_KEYS}
    if not all(entry["match"] for entry in counts.values()):
        return {"score": 0.0, "error": "a count is wrong", "counts": counts}

    estimates: dict[str, Any] = {}
    errors: list[float | None] = []
    for key in RATIO_KEYS:
        actual = _number(submission[key])
        error = None if actual is None else abs(actual - reference[key])
        errors.append(error)
        estimates[key] = {"agent": _shown(submission[key]), "reference": reference[key],
                          "match": _matches(actual, reference[key]), "abs_error": error}
    for key in CI_KEYS:
        value = submission[key]
        bounds = value if isinstance(value, list) and len(value) == 2 else [None, None]
        comparisons = list(zip(map(_number, bounds), reference[key]))
        ok = all(_matches(actual, expected) for actual, expected in comparisons)
        bound_errors = [None if actual is None else abs(actual - expected)
                        for actual, expected in comparisons]
        errors.extend(bound_errors)
        estimates[key] = {"agent": _shown(value), "reference": reference[key],
                          "match": ok, "abs_error": bound_errors}
    matched = sum(entry["match"] for entry in estimates.values())
    return {"score": matched / len(estimates), "counts": counts, "estimates": estimates,
            "max_abs_error": None if None in errors else max(errors)}


def score_output_bundle(*, results_path: Path, reference_path: Path) -> dict[str, Any]:
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    try:
        submission = json.loads(results_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {"score": 0.0, "error": f"missing submission: {results_path}"}
    except (ValueError, RecursionError) as exc:  # bad UTF-8 or JSON, an over-long integer, deep nesting
        return {"score": 0.0, "error": f"invalid submission JSON: {exc}"}
    return score_submission(submission, reference)
