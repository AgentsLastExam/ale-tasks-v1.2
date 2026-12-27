"""Scoring for legal/legal_dr_fees_01: v1.1's scripts/score_outputs.py (2e91edd), changed as below.

Rule, as in v1.1: three amounts per case, institution fee, arbitrator remuneration and total fee.
Each amount counts when it lies within RMB 0.01 of the key, bounds included (TOLERANCE): that
accepts half-up rounding and truncation to cents, and a total written as the sum of rounded
components or as the rounded sum. A case is worth 20 points, 7 + 7 + 6 (COMPONENT_WEIGHTS).

Changes from v1.1:
- Eleven cases (CASE_IDS), v1.1's five and six more, 220 points; the reward is points / 220.
- The 33 amounts come from the answer key (assets/answer_key.json: v1.1's reference
  answer_key.json, equal to v1.1's inline ANSWER_KEY, for Cases 1-5, and Cases 6-11); v1.1
  required that file to exist, then scored against constants in this module.
- Amounts written with '¥', '￥', 'CNY', '人民币' or 'yuan', before or after the number, parse, as
  'RMB', '元' and thousands commas did.
- `cases` may be a mapping keyed by case id (the shape of the key itself), not only a list.
- A field that fails to parse or to compare (NaN, an exponent past Decimal's range, an object)
  loses only its own points; v1.1 zeroed the whole submission on the exception.
Unchanged: field aliases, case-id normalisation ('Case 5', 'case-3', 5), positional fallback for
rows without an id, extra fields and notes ignored.
Row identification and reconciliation are diagnostics only. A zero gap means the submitted
cent amounts add up, not that they are correct or were derived by a particular method.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

TOLERANCE = Decimal("0.01")
CASE_IDS = [f"case_{n}" for n in range(1, 12)]

COMPONENT_WEIGHTS = {
    "institution_fee_rmb": 7.0,
    "arbitrator_remuneration_rmb": 7.0,
    "total_fee_rmb": 6.0,
}

FIELD_ALIASES = {
    "institution_fee_rmb": ("institution_fee_rmb", "institution_fee", "inst", "inst_fee"),
    "arbitrator_remuneration_rmb": (
        "arbitrator_remuneration_rmb",
        "arbitrator_remuneration",
        "arb",
        "arb_fee",
        "arbitrator_fee",
    ),
    "total_fee_rmb": ("total_fee_rmb", "total_fee", "total"),
}

UNIT_TEXT = re.compile(r"人民币|rmb|cny|yuan|[,¥￥元]", re.IGNORECASE)
ECHO = 80  # characters of a submitted value echoed in the report


def load_key(raw: dict) -> dict[str, dict[str, Decimal]]:
    """The 33 amounts from answer_key.json; a key that does not match this rule is a bug."""
    weights = {k: float(v) for k, v in raw["component_weights"].items()}
    if weights != COMPONENT_WEIGHTS or Decimal(raw["tolerance_rmb"]) != TOLERANCE:
        raise ValueError(f"answer key weights/tolerance differ from the scorer: {raw}")
    key = {cid: {f: Decimal(case[f]) for f in COMPONENT_WEIGHTS} for cid, case in raw["cases"].items()}
    if list(key) != CASE_IDS:
        raise ValueError(f"answer key cases: {list(key)}")
    return key


def _parse_decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float | Decimal):
        text = str(value)
    elif isinstance(value, str):
        text = UNIT_TEXT.sub("", value).strip()
    else:
        return None
    if not text:
        return None
    try:
        return Decimal(text)
    except ArithmeticError:
        return None


def _normalize_case_id(value: Any) -> str | None:
    if isinstance(value, str):
        cleaned = value.strip().lower().replace(" ", "_").replace("-", "_")
        if cleaned.startswith("case_"):
            suffix = cleaned.removeprefix("case_")
        elif cleaned.startswith("case"):
            suffix = cleaned.removeprefix("case").strip("_")
        else:
            suffix = cleaned
        if suffix.isdigit() and len(suffix) < 10:
            try:
                return f"case_{int(suffix)}"
            except ValueError:  # digits int() refuses, such as superscripts
                pass
    if isinstance(value, int) and abs(value) < 10**9:
        return f"case_{value}"
    return None


def _rows_of_mapping(mapping: dict) -> list[dict]:
    rows = []
    for key, value in mapping.items():
        if isinstance(value, dict):
            case = dict(value)
            case.setdefault("case_id", key)
            rows.append(case)
    return rows


def _extract_cases(payload: Any) -> dict[str, tuple[dict, bool, int]]:
    if isinstance(payload, dict) and isinstance(payload.get("cases"), list):
        iterable = payload["cases"]
    elif isinstance(payload, dict) and isinstance(payload.get("cases"), dict):
        iterable = _rows_of_mapping(payload["cases"])
    elif isinstance(payload, list):
        iterable = payload
    elif isinstance(payload, dict):
        iterable = _rows_of_mapping(payload)
    else:
        iterable = []

    cases = {}
    for index, item in enumerate(iterable, start=1):
        if not isinstance(item, dict):
            continue
        explicit_id = _normalize_case_id(item.get("case_id", item.get("case", item.get("id"))))
        case_id = explicit_id or f"case_{index}"
        count = cases[case_id][2] + 1 if case_id in cases else 1
        cases[case_id] = item, explicit_id is None, count
    return cases


def _raw_value(case: dict[str, Any], expected_field: str) -> tuple[bool, Any]:
    for key in FIELD_ALIASES[expected_field]:
        if key in case:
            return True, case[key]
    return False, None


def _echo(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value) if not isinstance(value, str) else value
    return text if len(text) <= ECHO else text[:ECHO] + "..."


def _reconciliation(amounts: dict[str, Decimal]) -> dict[str, Any] | None:
    """Total minus components in cents; do not round submitted values into agreement."""
    if len(amounts) != len(COMPONENT_WEIGHTS):
        return None
    try:
        subcent = [field for field, value in amounts.items() if value != value.quantize(Decimal("0.01"))]
    except ArithmeticError:
        return None
    if subcent:
        return {"subcent_fields": subcent, "gap_cents": None}
    cents = {field: int(value * 100) for field, value in amounts.items()}
    gap = cents["total_fee_rmb"] - cents["institution_fee_rmb"] - cents["arbitrator_remuneration_rmb"]
    return {"subcent_fields": [], "gap_cents": gap}


def score_submission(payload: Any, key: dict[str, dict[str, Decimal]]) -> dict[str, Any]:
    """Score a parsed JSON payload; 0.0-1.0 score with per-field details (all JSON-safe)."""
    submitted_cases = _extract_cases(payload)
    total_points = sum(COMPONENT_WEIGHTS.values()) * len(key)
    earned = 0.0
    details: dict[str, dict[str, Any]] = {}

    for case_id, expected in key.items():
        selected = submitted_cases.get(case_id)
        case_details: dict[str, Any] = {"present": selected is not None, "components": {}, "reconciliation": None}
        details[case_id] = case_details
        if selected is None:
            continue
        case, positional, count = selected
        case_details.update(id_from_position=positional, rows_for_case=count)
        amounts = {}
        for field, weight in COMPONENT_WEIGHTS.items():
            present, raw = _raw_value(case, field)
            expected_value = expected[field]
            error = None
            submitted_value = None
            try:
                submitted_value = _parse_decimal(raw)
                correct = submitted_value is not None and abs(submitted_value - expected_value) <= TOLERANCE
            except ArithmeticError as exc:  # NaN comparison, overflow: this field only
                correct, error = False, f"{type(exc).__name__}"
            if correct:
                earned += weight
            if submitted_value is not None and submitted_value.is_finite():
                amounts[field] = submitted_value
            component = {
                "submitted": _echo(submitted_value if submitted_value is not None else (raw if present else None)),
                "expected": str(expected_value),
                "correct": bool(correct),
                "points": weight if correct else 0.0,
                "max_points": weight,
            }
            if error:
                component["error"] = error
            elif present and submitted_value is None:
                component["error"] = "not a number"
            case_details["components"][field] = component
        case_details["reconciliation"] = _reconciliation(amounts)

    score = min(1.0, max(0.0, earned / total_points)) if total_points else 0.0
    return {
        "score": round(score, 10),
        "points": round(earned, 4),
        "max_points": total_points,
        "details": details,
    }
