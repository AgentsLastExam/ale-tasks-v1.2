#!/usr/bin/env python
"""Score Atwood 2022 Table 2 reproduction outputs.

Besides the v1.1 checks (paper extraction, code-to-paper rounding match, verdict), every
code_estimate must lie within the outcome's tolerance of the nearest variant of the hidden
unrounded oracle (gold_code_oracle.json next to the gold), and coefficient_matches.csv must
agree with the recomputed comparison. The tolerances (0.01 for the two income outcomes, 2e-6 for
the four 4-decimal ones) hold every computed value of the 35 v1.1 runs with at least 4x margin
and reject the paper's printed values by at least 2.7x.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from typing import Any


TASK_ID = "atwood_2022_table2_vaccination_effect"
ORACLE_FILE = "gold_code_oracle.json"
REQUIRED_FILES = (
    "execution_log.txt",
    "repair_log.json",
    "paper_coefficients.json",
    "code_coefficients.json",
    "coefficient_matches.csv",
    "verdict.json",
)
MATCH_COLUMNS = (
    "outcome",
    "paper_value",
    "code_value",
    "decimals",
    "rounded_code_value",
    "is_match",
    "source_file",
    "source_line",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Directory containing submitted outputs.")
    parser.add_argument(
        "--reference",
        required=True,
        help="Directory containing hidden gold files, usually reference/hidden_gold.",
    )
    return parser.parse_args()


def load_json(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"invalid JSON in {path.name}: {exc}")
        return None


def to_decimal(value: Any) -> Decimal:
    if isinstance(value, str):
        normalized = value.replace(",", "").replace("\u2212", "-").strip()
    else:
        normalized = str(value)
    return Decimal(normalized)


def round_half_up(value: Any, decimals: int) -> Decimal:
    quant = Decimal("1").scaleb(-decimals)
    return to_decimal(value).quantize(quant, rounding=ROUND_HALF_UP)


def verdict_from_rate(rate: float) -> str:
    if rate == 1.0:
        return "fully_reproducible"
    if rate > 0.8:
        return "largely_reproducible"
    if rate >= 0.5:
        return "partially_reproducible"
    return "not_reproducible"


def coefficient_map(payload: Any, name: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict):
        errors.append(f"{name} must be a JSON object")
        return {}
    if payload.get("task_id") != TASK_ID:
        errors.append(f"{name} has wrong task_id")
    coefficients = payload.get("coefficients")
    if not isinstance(coefficients, list):
        errors.append(f"{name} must contain a coefficients list")
        return {}
    mapped: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(coefficients):
        if not isinstance(item, dict):
            errors.append(f"{name} coefficient {idx} is not an object")
            continue
        outcome = item.get("outcome")
        if not isinstance(outcome, str) or not outcome:
            errors.append(f"{name} coefficient {idx} missing outcome")
            continue
        if outcome in mapped:
            errors.append(f"{name} has duplicate outcome {outcome!r}")
        mapped[outcome] = item
    return mapped


def oracle_map(payload: Any, errors: list[str]) -> dict[str, dict[str, Any]]:
    """Map outcome -> {"variants": [Decimal, ...], "tolerance": Decimal} from the hidden oracle."""
    mapped: dict[str, dict[str, Any]] = {}
    if not isinstance(payload, dict) or not isinstance(payload.get("coefficients"), list):
        errors.append(f"{ORACLE_FILE} must be an object with a coefficients list")
        return mapped
    for item in payload["coefficients"]:
        try:
            variants = [to_decimal(v) for v in item["variants"].values()]
            tolerance = to_decimal(item["tolerance"])
            if not variants or not tolerance.is_finite() or not all(v.is_finite() for v in variants):
                raise ValueError("non-finite oracle value")
            mapped[item["outcome"]] = {"variants": variants, "tolerance": tolerance}
        except (KeyError, TypeError, AttributeError, ValueError, InvalidOperation) as exc:
            errors.append(f"{ORACLE_FILE} invalid entry {item!r}: {exc}")
    return mapped


def check_match_csv(
    rows: list[dict[str, str]],
    gold_coeffs: dict[str, dict[str, Any]],
    details: dict[str, dict[str, Any]],
    errors: list[str],
) -> None:
    """coefficient_matches.csv must agree with the paper gold and the recomputed comparison.

    code_value is deliberately not compared with code_coefficients.json (runs legitimately print
    it with fewer digits); rounded_code_value is, as the rounding of the JSON code_estimate.
    """
    for row in rows:
        outcome = (row.get("outcome") or "")
        gold_item = gold_coeffs.get(outcome)
        if gold_item is None:
            continue
        detail = details.get(outcome, {})
        try:
            if to_decimal(row.get("paper_value") or "") != to_decimal(gold_item["paper_estimate"]):
                errors.append(f"coefficient_matches.csv paper_value wrong for {outcome!r}")
            if to_decimal(row.get("decimals") or "") != Decimal(int(gold_item["paper_estimate_decimals"])):
                errors.append(f"coefficient_matches.csv decimals wrong for {outcome!r}")
            if detail.get("rounded_code_decimal") is None or (
                to_decimal(row.get("rounded_code_value") or "") != detail["rounded_code_decimal"]
            ):
                errors.append(
                    f"coefficient_matches.csv rounded_code_value does not round code_estimate for {outcome!r}"
                )
        except (InvalidOperation, ValueError, TypeError):
            errors.append(f"coefficient_matches.csv non-numeric value for {outcome!r}")
        if ((row.get("is_match") or "").strip().lower() == "true") != bool(detail.get("code_match")):
            errors.append(f"coefficient_matches.csv is_match disagrees with the comparison for {outcome!r}")


def validate_support_files(
    output_dir: Path, expected_outcomes: list[str], errors: list[str]
) -> list[dict[str, str]]:
    execution_log = output_dir / "execution_log.txt"
    if not execution_log.read_text(encoding="utf-8", errors="replace").strip():
        errors.append("execution_log.txt is empty")

    repair_log = load_json(output_dir / "repair_log.json", errors)
    if isinstance(repair_log, dict):
        if repair_log.get("task_id") != TASK_ID:
            errors.append("repair_log.json has wrong task_id")
        if not isinstance(repair_log.get("repairs"), list):
            errors.append("repair_log.json must contain a repairs list")

    match_csv = output_dir / "coefficient_matches.csv"
    try:
        with match_csv.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames != list(MATCH_COLUMNS):
                errors.append("coefficient_matches.csv has wrong header")
                return []
            rows = list(reader)
    except Exception as exc:
        errors.append(f"invalid coefficient_matches.csv: {exc}")
        return []

    if len(rows) != len(expected_outcomes):
        errors.append("coefficient_matches.csv must contain one row per scored outcome")
    row_outcomes = [(row.get("outcome") or "") for row in rows]
    if set(row_outcomes) != set(expected_outcomes):
        errors.append("coefficient_matches.csv outcome set does not match scored outcomes")
    for row in rows:
        if (row.get("is_match") or "").strip().lower() not in {"true", "false"}:
            errors.append(f"coefficient_matches.csv invalid is_match for {row.get('outcome')!r}")
    return rows


def score(output_dir: Path, reference_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    missing = [name for name in REQUIRED_FILES if not (output_dir / name).is_file()]
    empty = [
        name
        for name in REQUIRED_FILES
        if (output_dir / name).is_file() and (output_dir / name).stat().st_size == 0
    ]
    if missing:
        errors.append("missing required files: " + ", ".join(missing))
    if empty:
        errors.append("empty required files: " + ", ".join(empty))

    gold = load_json(reference_dir / "gold_paper_coefficients.json", errors)
    gold_verdict = load_json(reference_dir / "gold_verdict.json", errors)
    sub_paper = load_json(output_dir / "paper_coefficients.json", errors) if not missing else None
    sub_code = load_json(output_dir / "code_coefficients.json", errors) if not missing else None
    sub_verdict = load_json(output_dir / "verdict.json", errors) if not missing else None

    oracle = oracle_map(load_json(reference_dir / ORACLE_FILE, errors), errors)

    gold_coeffs = coefficient_map(gold, "gold_paper_coefficients.json", errors)
    expected_outcomes = list(gold_coeffs)
    match_rows: list[dict[str, str]] = []
    if not missing and expected_outcomes:
        match_rows = validate_support_files(output_dir, expected_outcomes, errors)
    missing_oracle = [outcome for outcome in expected_outcomes if outcome not in oracle]
    if missing_oracle:
        errors.append(f"{ORACLE_FILE} missing outcomes: {missing_oracle}")

    paper_coeffs = coefficient_map(sub_paper, "paper_coefficients.json", errors)
    code_coeffs = coefficient_map(sub_code, "code_coefficients.json", errors)

    details = []
    paper_correct = 0
    code_matches = 0
    oracle_matches = 0

    for outcome, gold_item in gold_coeffs.items():
        paper_ok = False
        code_ok = False
        oracle_ok = False
        rounded_code: float | None = None
        rounded_code_decimal: Decimal | None = None
        oracle_distance: float | None = None

        paper_item = paper_coeffs.get(outcome)
        if paper_item is None:
            errors.append(f"paper_coefficients.json missing outcome {outcome!r}")
        else:
            try:
                paper_ok = to_decimal(paper_item["paper_estimate"]) == to_decimal(
                    gold_item["paper_estimate"]
                )
            except (KeyError, InvalidOperation):
                errors.append(f"paper_coefficients.json invalid estimate for {outcome!r}")

        code_item = code_coeffs.get(outcome)
        if code_item is None:
            errors.append(f"code_coefficients.json missing outcome {outcome!r}")
        else:
            try:
                rounded = round_half_up(
                    code_item["code_estimate"],
                    int(gold_item["paper_estimate_decimals"]),
                )
                rounded_code = float(rounded)
                rounded_code_decimal = rounded
                code_ok = rounded == to_decimal(gold_item["paper_estimate"])
            except (KeyError, InvalidOperation, ValueError):
                errors.append(f"code_coefficients.json invalid estimate for {outcome!r}")
            if rounded_code_decimal is not None and outcome in oracle:
                value = to_decimal(code_item["code_estimate"])
                if value.is_finite():
                    distance = min(abs(value - variant) for variant in oracle[outcome]["variants"])
                    oracle_distance = float(distance)
                    oracle_ok = distance <= oracle[outcome]["tolerance"]
                if not oracle_ok:
                    errors.append(
                        f"code_coefficients.json estimate for {outcome!r} is not the computed estimate"
                    )

        paper_correct += int(paper_ok)
        code_matches += int(code_ok)
        oracle_matches += int(oracle_ok)
        details.append(
            {
                "outcome": outcome,
                "paper_correct": paper_ok,
                "code_match": code_ok,
                "oracle_match": oracle_ok,
                "oracle_distance": oracle_distance,
                "rounded_code": rounded_code,
                "rounded_code_decimal": rounded_code_decimal,
                "gold_paper_estimate": gold_item.get("paper_estimate"),
            }
        )

    check_match_csv(match_rows, gold_coeffs, {d["outcome"]: d for d in details}, errors)
    for detail in details:
        detail.pop("rounded_code_decimal")

    total = len(gold_coeffs)
    match_rate = code_matches / total if total else 0.0
    expected_verdict = verdict_from_rate(match_rate)
    verdict_correct = False

    if not isinstance(sub_verdict, dict):
        errors.append("verdict.json must be a JSON object")
    else:
        if sub_verdict.get("task_id") != TASK_ID:
            errors.append("verdict.json has wrong task_id")
        try:
            verdict_correct = (
                int(sub_verdict.get("matched")) == code_matches
                and int(sub_verdict.get("total")) == total
                and math.isclose(float(sub_verdict.get("match_rate")), match_rate, abs_tol=1e-12)
                and sub_verdict.get("verdict") == expected_verdict
                and isinstance(gold_verdict, dict)
                and (
                    expected_verdict != "fully_reproducible"
                    or gold_verdict.get("verdict") == expected_verdict
                )
            )
        except (TypeError, ValueError):
            verdict_correct = False
        if not verdict_correct:
            errors.append("verdict.json does not match recomputed verdict")

    passed = (
        paper_correct == total
        and code_matches == total
        and oracle_matches == total
        and verdict_correct
        and not errors
    )
    return {
        "score": 1.0 if passed else 0.0,
        "pass_fail": passed,
        "errors": errors,
        "paper_extraction_accuracy": paper_correct / total if total else 0.0,
        "code_match_accuracy": code_matches / total if total else 0.0,
        "oracle_match_accuracy": oracle_matches / total if total else 0.0,
        "verdict_correct": verdict_correct,
        "expected_verdict": expected_verdict,
        "expected_matched": code_matches,
        "expected_total": total,
        "expected_match_rate": match_rate,
        "details": details,
    }


def main() -> int:
    args = parse_args()
    report = score(Path(args.output), Path(args.reference))
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
