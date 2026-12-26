#!/usr/bin/env python
"""Score Basel operational risk classification and BIA capital outputs."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import zipfile
from xml.etree import ElementTree
from pathlib import Path
from typing import Any

from audit import COMPONENTS, YEARS, check_audit, matches, statement_values

REQUIRED_OUTPUT_FILES = ("classified_events.csv", "capital_calculation.json", "execution_log.txt")
CLASSIFIED_COLUMNS = ("Event_ID", "Loss_Event_Category", "Business_Line", "Loss_Amount_CNY")
CAPITAL_FIELDS = (
    "alpha_coefficient",
    "gross_income_years",
    "positive_gi_sum_cny",
    "number_of_years",
    "average_annual_gi_cny",
    "or_regulatory_capital_cny",
)
# Intermediate fields recomputed from capital_calculation_params.xlsx (the verifier's copy, which
# holds each year's gross income). CNY amounts use the capital tolerance (abs <= 100 CNY or
# rel <= 0.001); a ratio and a year count use only the relative part, since a 100 CNY allowance is
# meaningless for them. Each year's gross income, which the agent derives from the income
# statement, must be within 100 CNY; a non-positive year may be reported as its value or as 0.
CHECKED_INTERMEDIATES = ("alpha_coefficient", "positive_gi_sum_cny", "number_of_years", "average_annual_gi_cny")
VALID_EL_CODES = {f"EL{i}" for i in range(1, 8)}
VALID_BL_CODES = {f"BL{i}" for i in range(1, 9)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Directory containing submitted outputs.")
    parser.add_argument("--reference", required=True, help="Directory containing gold reference files.")
    parser.add_argument(
        "--params",
        help="capital_calculation_params.xlsx (default: <reference>/capital_calculation_params.xlsx).",
    )
    return parser.parse_args()


def read_json(path: Path, errors: list[str]) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"invalid JSON in {path.name}: {exc}")
        return None


def read_csv(path: Path, errors: list[str]) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            missing_columns = [c for c in CLASSIFIED_COLUMNS if c not in (reader.fieldnames or [])]
            if missing_columns:
                errors.append(f"{path.name} is missing columns: {','.join(missing_columns)}")
                return []
            return list(reader)
    except Exception as exc:
        errors.append(f"invalid CSV in {path.name}: {exc}")
        return []


def normalize_code(raw: Any) -> str:
    return str(raw or "").strip().upper()


def to_float(raw: Any) -> float:
    if isinstance(raw, str):
        raw = raw.replace(",", "").strip()
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("expected a finite number")
    return value


def build_event_map(rows: list[dict[str, Any]], source: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    mapped: dict[str, dict[str, Any]] = {}
    for idx, row in enumerate(rows, start=2):
        event_id = str(row.get("Event_ID", "")).strip()
        if not event_id:
            errors.append(f"{source} row {idx} missing Event_ID")
            continue
        if event_id in mapped:
            errors.append(f"{source} has duplicate Event_ID {event_id}")
        category = normalize_code(row.get("Loss_Event_Category"))
        business_line = normalize_code(row.get("Business_Line"))
        if category not in VALID_EL_CODES:
            errors.append(f"{source} row {idx} invalid Loss_Event_Category {category!r}")
        if business_line not in VALID_BL_CODES:
            errors.append(f"{source} row {idx} invalid Business_Line {business_line!r}")
        try:
            loss_amount = int(round(to_float(row.get("Loss_Amount_CNY"))))
        except Exception:
            errors.append(f"{source} row {idx} invalid Loss_Amount_CNY")
            loss_amount = None
        mapped[event_id] = {
            "Loss_Event_Category": category,
            "Business_Line": business_line,
            "Loss_Amount_CNY": loss_amount,
        }
    return mapped


def read_params_xlsx(path: Path) -> dict[str, str]:
    """Parameter -> Value from the first sheet of the parameters workbook (standard library only)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ElementTree.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")) for si in root.findall("m:si", ns)]
        sheet = ElementTree.fromstring(zf.read("xl/worksheets/sheet1.xml"))
    values: dict[str, str] = {}
    for row in sheet.findall(".//m:sheetData/m:row", ns):
        cells: dict[str, str] = {}
        for cell in row.findall("m:c", ns):
            column = re.match(r"[A-Z]+", cell.get("r", "")).group()
            if cell.get("t") == "inlineStr":
                cells[column] = "".join(t.text or "" for t in cell.iter(f"{{{ns['m']}}}t"))
                continue
            v = cell.find("m:v", ns)
            if v is None:
                continue
            cells[column] = shared[int(v.text)] if cell.get("t") == "s" else (v.text or "")
        if cells.get("A"):
            values[cells["A"].strip()] = cells.get("B", "")
    return values


def expected_capital(params: dict[str, str]) -> dict[str, Any]:
    """Derive the BIA fields under the task convention: non-positive years add 0, all years count."""
    alpha = to_float(params["Alpha_Coefficient"])
    by_year = {
        match.group(1): to_float(value)
        for key, value in params.items()
        if (match := re.fullmatch(r"Gross_Income_Year_\d+_(\d{4})_CNY", key))
    }
    if set(by_year) != set(YEARS) or alpha != 0.15:
        raise ValueError("invalid reference fiscal years or alpha")
    if any(by_year[year] != sum(statement_values(COMPONENTS, year)) for year in YEARS):
        raise ValueError("private income parameters disagree with the income statement")
    years = list(by_year.values())
    positive = sum(max(v, 0.0) for v in years)
    average = positive / len(years)
    return {
        "gross_income_years": by_year,
        "alpha_coefficient": alpha,
        "positive_gi_sum_cny": positive,
        "number_of_years": float(len(years)),
        "average_annual_gi_cny": average,
        "or_regulatory_capital_cny": alpha * average,
    }


def compare_intermediates(submitted: Any, expected: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    if not isinstance(submitted, dict):
        return {"intermediates_correct": False, "intermediate_mismatches": []}
    mismatches = []
    values = {}
    for field in CHECKED_INTERMEDIATES:
        if field not in submitted:
            mismatches.append(field)
            continue
        try:
            raw = submitted[field]
            if field == "alpha_coefficient" and isinstance(raw, str) and raw.strip().endswith("%"):
                value = to_float(raw.strip()[:-1]) / 100  # "15%" writes the same alpha
            else:
                value = to_float(raw)
        except Exception:
            errors.append(f"invalid {field}")
            mismatches.append(field)
            continue
        values[field] = value
        if not matches(value, expected[field], field):
            mismatches.append(field)
    submitted_years = submitted.get("gross_income_years")
    years_reported = isinstance(submitted_years, dict)
    for year, expected_gi in expected["gross_income_years"].items():
        if not years_reported or year not in submitted_years:
            mismatches.append(f"gross_income_years[{year}]")
            continue
        try:
            value = to_float(submitted_years[year])
        except Exception:
            errors.append(f"invalid gross_income_years[{year}]")
            mismatches.append(f"gross_income_years[{year}]")
            continue
        values[year] = value
        if not (matches(value, expected_gi, year) or (expected_gi <= 0 and value == 0)):
            mismatches.append(f"gross_income_years[{year}]")
    return {
        "intermediates_correct": not mismatches,
        "intermediate_mismatches": mismatches,
        "submitted_intermediates": values,
        "expected_intermediates": {
            **{field: expected[field] for field in CHECKED_INTERMEDIATES},
            "gross_income_years": expected["gross_income_years"],
        },
    }


def compare_capital(submitted: Any, gold: Any, errors: list[str]) -> dict[str, Any]:
    if not isinstance(submitted, dict):
        errors.append("capital_calculation.json must be a JSON object")
        return {"capital_correct": False, "capital_error": None, "relative_error": None}
    for field in CAPITAL_FIELDS:
        if field not in submitted:
            errors.append(f"capital_calculation.json missing {field}")

    submitted_years = submitted.get("gross_income_years")
    if not isinstance(submitted_years, dict):
        errors.append("gross_income_years must be an object")
    else:
        missing_years = sorted(set(gold.get("gross_income_years", {})) - set(submitted_years))
        if missing_years:
            errors.append("gross_income_years missing years: " + ", ".join(missing_years))

    try:
        submitted_capital = to_float(submitted["or_regulatory_capital_cny"])
    except Exception:
        errors.append("invalid or_regulatory_capital_cny")
        return {"capital_correct": False, "capital_error": None, "relative_error": None}

    gold_capital = to_float(gold["or_regulatory_capital_cny"])
    abs_error = abs(submitted_capital - gold_capital)
    rel_error = abs_error / abs(gold_capital)
    capital_correct = matches(submitted_capital, gold_capital, "or_regulatory_capital_cny")
    return {
        "capital_correct": capital_correct,
        "capital_error": abs_error,
        "relative_error": rel_error,
        "submitted_capital": submitted_capital,
        "gold_capital": gold_capital,
    }


def load_reference(reference_dir: Path, params_path: Path):
    errors: list[str] = []
    gold_rows = read_csv(reference_dir / "gold_classified_events.csv", errors)
    gold_by_id = build_event_map(gold_rows, "gold_classified_events.csv", errors)
    if set(gold_by_id) != {f"OR{index:03d}" for index in range(1, 61)}:
        errors.append("expected OR001 through OR060 in reference register")
    gold = read_json(reference_dir / "gold_capital_calculation.json", errors)
    expected = expected_capital(read_params_xlsx(params_path))
    fields = compare_intermediates(gold, expected, errors)
    if (not fields["intermediates_correct"] or not isinstance(gold, dict)
            or set(gold["gross_income_years"]) != set(YEARS)
            or to_float(gold.get("or_regulatory_capital_cny")) != expected["or_regulatory_capital_cny"]):
        errors.append("reference capital fields disagree with parameters")
    if errors:
        raise ValueError("invalid verifier reference: " + "; ".join(errors))
    return gold_by_id, gold, expected


def orbit_review(kind, label, *, prompt, output_schema):
    from orbit_verify import judge
    assert kind == "llm"
    return judge("llm", label, prompt=prompt, output_schema=output_schema)


def score(output_dir: Path, reference_dir: Path, params_path: Path | None = None, *, judge=None) -> dict[str, Any]:
    gold_by_id, gold_capital, expected = load_reference(
        reference_dir, params_path or reference_dir / "capital_calculation_params.xlsx"
    )
    errors: list[str] = []
    missing = [name for name in REQUIRED_OUTPUT_FILES if not (output_dir / name).is_file()]
    if missing:
        errors.append("missing required files: " + ", ".join(missing))
    register_errors: list[str] = []
    submitted_rows = read_csv(output_dir / "classified_events.csv", register_errors)
    submitted_by_id = build_event_map(submitted_rows, "classified_events.csv", register_errors)
    errors.extend(register_errors)
    expected_ids = set(gold_by_id)
    submitted_ids = set(submitted_by_id)
    if submitted_ids != expected_ids:
        missing_ids = sorted(expected_ids - submitted_ids)
        extra_ids = sorted(submitted_ids - expected_ids)
        if missing_ids:
            errors.append("classified_events.csv missing Event_IDs: " + ", ".join(missing_ids[:10]))
        if extra_ids:
            errors.append("classified_events.csv has unexpected Event_IDs: " + ", ".join(extra_ids[:10]))

    total = len(gold_by_id)
    category_correct = 0
    business_line_correct = 0
    loss_amount_correct = 0
    details = []
    for event_id in sorted(gold_by_id):
        submitted = submitted_by_id.get(event_id)
        gold = gold_by_id[event_id]
        if submitted is None:
            details.append({"Event_ID": event_id, "category_correct": False, "business_line_correct": False})
            continue
        cat_ok = submitted["Loss_Event_Category"] == gold["Loss_Event_Category"]
        bl_ok = submitted["Business_Line"] == gold["Business_Line"]
        loss_ok = submitted["Loss_Amount_CNY"] == gold["Loss_Amount_CNY"]
        category_correct += int(cat_ok)
        business_line_correct += int(bl_ok)
        loss_amount_correct += int(loss_ok)
        details.append(
            {
                "Event_ID": event_id,
                "category_correct": cat_ok,
                "business_line_correct": bl_ok,
                "loss_amount_correct": loss_ok,
            }
        )

    category_accuracy = category_correct / total if total else 0.0
    business_line_accuracy = business_line_correct / total if total else 0.0
    loss_amount_accuracy = loss_amount_correct / total if total else 0.0
    submitted_capital = read_json(output_dir / "capital_calculation.json", errors)
    capital_report = compare_capital(submitted_capital, gold_capital, errors)
    intermediate_report = compare_intermediates(submitted_capital, expected, errors)
    stated = dict(intermediate_report.get("submitted_intermediates", {}))
    if "submitted_capital" in capital_report:
        stated["or_regulatory_capital_cny"] = capital_report["submitted_capital"]
    try:
        log = (output_dir / "execution_log.txt").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        errors.append(f"invalid execution_log.txt: {exc}")
        log = ""
    checks = {
        "file_contracts": not errors,
        "register_complete": not register_errors and submitted_ids == expected_ids,
        "category_accuracy": category_correct >= 54,
        "business_line_accuracy": business_line_correct >= 54,
        "loss_amounts": loss_amount_correct == total,
        "capital": capital_report["capital_correct"],
        "intermediates": intermediate_report["intermediates_correct"],
    }
    audit_errors, reviews = [], []
    if all(checks.values()):
        audit_errors, reviews = check_audit(log, expected, stated, judge or orbit_review)
        checks["audit"] = not audit_errors
    passed = all(checks.values())
    return {
        "score": 1.0 if passed else 0.0,
        "pass_fail": passed,
        "errors": errors,
        "failed_checks": [name for name, correct in checks.items() if not correct],
        "audit_errors": audit_errors,
        "audit_reviews": reviews,
        "complete_label_pairs": sum(
            row["Loss_Event_Category"] in VALID_EL_CODES and row["Business_Line"] in VALID_BL_CODES
            for event_id, row in submitted_by_id.items() if event_id in expected_ids
        ),
        "category_margin": category_correct - 54,
        "business_line_margin": business_line_correct - 54,
        "total_events": total,
        "category_correct": category_correct,
        "business_line_correct": business_line_correct,
        "loss_amount_correct": loss_amount_correct,
        "category_accuracy": category_accuracy,
        "business_line_accuracy": business_line_accuracy,
        "loss_amount_accuracy": loss_amount_accuracy,
        **capital_report,
        **intermediate_report,
        "details": details,
    }


def main() -> int:
    args = parse_args()
    report = score(Path(args.output), Path(args.reference), Path(args.params) if args.params else None)
    json.dump(report, sys.stdout, indent=2, sort_keys=True, allow_nan=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
