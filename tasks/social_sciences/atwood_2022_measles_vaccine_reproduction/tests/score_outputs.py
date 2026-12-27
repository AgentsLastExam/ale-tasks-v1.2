#!/usr/bin/env python
"""Score Atwood 2022 Table 2 reproduction outputs.

Besides the v1.1 checks (paper extraction, code-to-paper rounding match, verdict), every
code_estimate must lie within the outcome's tolerance of the nearest variant of the hidden
unrounded oracle (gold_code_oracle.json next to the gold), and coefficient_matches.csv must
agree with the recomputed comparison. The run record corroborates the reported estimates;
it does not establish that the submitted analysis was executed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import posixpath
import re
import sys
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from pathlib import Path
from typing import Any

import fastjsonschema


TASK_ID = "atwood_2022_table2_vaccination_effect"
ORACLE_FILE = "gold_code_oracle.json"
OUTCOMES = ("Income", "Income if >0", "ln Income", "Poverty", "Employed", "Hours worked")
TOLERANCES = {name: Decimal("0.01" if name in OUTCOMES[:2] else "2e-6") for name in OUTCOMES}
ALLOWED_REPAIRS = {"path_repair", "directory_creation", "graphics_suppression", "dependency_wiring",
                   "newline_or_delimiter_fix"}
NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+|(?=\.\d))(?:\.\d*)?(?:[eE][+-]?\d+)?")
LABEL = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(OUTCOMES, key=len, reverse=True))) + r")\b", re.I)
COEFFICIENT_FIELD = re.compile(r"\b(code(?:_estimate|_value)?|estimate|coef(?:ficient)?|beta|β|b)\s*[:=]\s*")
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
SCHEMAS = {
    name: fastjsonschema.compile(json.loads(
        (Path(__file__).parent / "schemas" / name.replace(".json", ".schema.json")).read_text()
    ))
    for name in REQUIRED_FILES if name.endswith(".json")
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Directory containing submitted outputs.")
    parser.add_argument(
        "--reference",
        required=True,
        help="Directory containing hidden gold files, usually reference/hidden_gold.",
    )
    return parser.parse_args()


def read_json(path: Path) -> Any:
    def number(text: str) -> float:
        value = float(text)
        if not math.isfinite(value):
            raise ValueError("non-finite number")
        return value

    return json.loads(path.read_text(encoding="utf-8-sig"), parse_float=number, parse_constant=number)


def validate_schema(payload: Any, name: str, errors: list[str]) -> bool:
    previous = len(errors)
    try:
        SCHEMAS[name](payload)
    except fastjsonschema.JsonSchemaValueException as exc:
        errors.append(f"{name}: {exc}")
    if isinstance(payload, dict) and payload.get("task_id") != TASK_ID:
        errors.append(f"{name} has wrong task_id")
    return previous == len(errors)


def load_json(path: Path, errors: list[str]) -> Any:
    if not path.is_file():
        return None
    try:
        payload = read_json(path)
    except (ValueError, RecursionError) as exc:
        errors.append(f"invalid JSON in {path.name}: {exc}")
        return None
    valid = validate_schema(payload, path.name, errors)
    if not valid and path.name == "verdict.json":
        return None
    return payload


def numeric_text(value: str) -> str:
    value = value.strip().replace("−", "-").replace("–", "-")
    return re.sub(r"(?<=\d)[ \u00a0\u2009\u202f](?=\d{3}(?!\d))", ",", value)


def to_decimal(value: Any) -> Decimal:
    if isinstance(value, str):
        value = numeric_text(value)
        if not NUMBER.fullmatch(value):
            raise InvalidOperation
        value = value.replace(",", "")
    result = Decimal(str(value))
    if not result.is_finite() or not math.isfinite(float(result)):
        raise InvalidOperation
    return result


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
    if set(mapped) != set(OUTCOMES):
        errors.append(f"{name} must contain exactly the six task.json outcomes")
    return mapped


def check_target(paper: Any, errors: list[str]) -> None:
    if isinstance(paper, dict):
        table = re.sub(r"[\s_.-]", "", str(paper.get("table_id")).lower())
        label = re.sub(r"[\s_-]", "", str(paper.get("row_label")).lower())
        if table not in {"table2", "2"} or label != "vaccinationeffect":
            errors.append("paper_coefficients.json: wrong table_id or row_label")


def display_agrees(item: dict[str, Any]) -> bool:
    display = item.get("paper_estimate_display")
    if not isinstance(display, str):
        return False
    text = numeric_text(display.strip().rstrip("*").strip())
    if "e" in text.lower():
        return False
    try:
        return (to_decimal(text) == to_decimal(item.get("paper_estimate"))
                and len(text.partition(".")[2]) == item.get("paper_estimate_decimals"))
    except InvalidOperation:
        return False


def references(directory: Path) -> tuple[dict, dict]:
    paper = read_json(directory / "gold_paper_coefficients.json")
    verdict = read_json(directory / "gold_verdict.json")
    oracle = read_json(directory / ORACLE_FILE)
    errors: list[str] = []
    validate_schema(paper, "paper_coefficients.json", errors)
    validate_schema(verdict, "verdict.json", errors)
    check_target(paper, errors)
    gold = coefficient_map(paper, "gold_paper_coefficients.json", errors)
    entries = coefficient_map(oracle, ORACLE_FILE, errors)
    if errors:
        raise ValueError("Invalid private references: " + "; ".join(errors))
    if (oracle.get("task_id") != TASK_ID or verdict["total"] != len(gold)
            or verdict["matched"] != len(gold) or verdict["match_rate"] != 1
            or verdict["verdict"] != verdict_from_rate(1)):
        raise ValueError("Inconsistent private task ID or verdict")
    variants = {}
    for outcome, item in gold.items():
        entry = entries[outcome]
        if (not display_agrees(item) or item["paper_estimate_decimals"] != (0 if outcome in OUTCOMES[:2] else 4)
                or to_decimal(entry["tolerance"]) != TOLERANCES[outcome]
                or not isinstance(entry.get("variants"), dict) or len(entry["variants"]) != 2):
            raise ValueError(f"Invalid private precision, tolerance or variants for {outcome}")
        if any(type(value) not in (int, float) for value in [entry["tolerance"], *entry["variants"].values()]):
            raise ValueError(f"Non-numeric private oracle entry for {outcome}")
        variants[outcome] = [to_decimal(value) for value in entry["variants"].values()]
        for value in variants[outcome]:
            if round_half_up(value, int(item["paper_estimate_decimals"])) != to_decimal(item["paper_estimate"]):
                raise ValueError(f"Inconsistent private estimates for {outcome}")
    return gold, variants


def export_agrees(exported: Decimal, estimate: Decimal, outcome: str) -> bool:
    difference = abs(exported - estimate)
    if difference > TOLERANCES[outcome]:
        return False
    half_unit = Decimal("0.5").scaleb(exported.normalize().as_tuple().exponent)
    return difference <= half_unit + abs(estimate) * Decimal("1e-14")


def meaningful(value: Any) -> bool:
    return (isinstance(value, str) and any(char.isalnum() for char in value)
            and value.strip().casefold() not in {"n/a", "na", "none", "null", "unknown", "todo", "placeholder"})


def source_path(value: Any) -> str:
    if not meaningful(value):
        return ""
    return posixpath.normpath(value.strip().replace("\\", "/")).casefold()


def check_source(row: dict, code: dict, log: str, errors: list[str]) -> bool:
    previous = len(errors)
    outcome = row["outcome"]
    source = source_path(code.get("source_file"))
    other = source_path(row["source_file"])
    filename = posixpath.basename(source)
    if not source or not other or not (source == other or source.endswith("/" + other)
                                       or other.endswith("/" + source)):
        errors.append(f"Missing or inconsistent source_file for {outcome!r}")
    if filename != "table2.do" and (
        not meaningful(filename) or filename in REQUIRED_FILES or filename.endswith((".do", ".pdf"))
        or filename in {"longrun_20002017_acs.dta", "case_counts_population.dta", "replication_package.zip"}
        or not re.search(r"(?<![\w.-])" + re.escape(filename) + r"(?![\w-]|\.\w)", log)
    ):
        errors.append(f"source_file for {outcome!r} must cite the estimation do-file or a logged translation/result file")
    lines = [code.get("source_line"), (row["source_line"] or "").strip() or None]
    try:
        numbers = {to_decimal(line) for line in lines if line is not None}
        if (len(numbers) > 1 or any(line < 1 or line != line.to_integral_value() for line in numbers)
                or (filename == "table2.do" and any(not 17 <= line <= 27 for line in numbers))):
            raise InvalidOperation
    except InvalidOperation:
        errors.append(f"Invalid or inconsistent source_line for {outcome!r}")
    return previous == len(errors)


def check_match_csv(
    rows: list[dict[str, str]],
    gold_coeffs: dict[str, dict[str, Any]],
    code_coeffs: dict[str, dict[str, Any]],
    log: str,
    details: dict[str, dict[str, Any]],
    errors: list[str],
) -> None:
    for row in rows:
        outcome = (row.get("outcome") or "")
        gold_item = gold_coeffs.get(outcome)
        if gold_item is None:
            continue
        detail = details[outcome]
        code = code_coeffs.get(outcome, {})
        detail["source_consistent"] = check_source(row, code, log, errors)
        decimals = int(gold_item["paper_estimate_decimals"])
        try:
            value = to_decimal(row["code_value"])
            detail["csv_code_agrees"] = (
                export_agrees(value, to_decimal(code.get("code_estimate")), outcome)
                and round_half_up(value, decimals) == detail["rounded_code_decimal"]
            )
        except InvalidOperation:
            detail["csv_code_agrees"] = False
        if not detail["csv_code_agrees"]:
            errors.append(f"coefficient_matches.csv code_value invalid or inconsistent for {outcome!r}")
        try:
            if to_decimal(row.get("paper_value") or "") != to_decimal(gold_item["paper_estimate"]):
                errors.append(f"coefficient_matches.csv paper_value wrong for {outcome!r}")
            if to_decimal(row.get("decimals") or "") != decimals:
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


def check_repairs(payload: Any, errors: list[str]) -> None:
    if not isinstance(payload, dict) or not isinstance(payload.get("repairs"), list):
        return
    for index, repair in enumerate(payload["repairs"]):
        if not isinstance(repair, dict):
            continue
        if not all(meaningful(repair.get(key)) for key in ("type", "file", "description")):
            errors.append(f"repair_log.json: incomplete repair {index}")
        elif re.sub(r"[\s-]+", "_", repair["type"].strip().casefold()) not in ALLOWED_REPAIRS:
            errors.append(f"repair_log.json: repair {index} has no permitted type in allowed_repairs.json")
        start, end = repair.get("line_start"), repair.get("line_end")
        lines = [line for line in (start, end) if isinstance(line, (int, float))]
        if lines != sorted(lines) or any(line < 1 for line in lines):
            errors.append(f"repair_log.json: invalid line range for repair {index}")


def logged_number(text: str) -> Decimal | None:
    match = NUMBER.match(text)
    if match and not re.match(r"\w|[.,]\d", text[match.end():]):
        try:
            return to_decimal(match.group())
        except InvalidOperation:
            pass
    return None


def logged_results(log: str) -> dict[str, list[Decimal | None]]:
    """Prefer final results and comparison rows to intermediate regression diagnostics."""
    results = {}
    priorities = {}
    comparison = False
    for line in log.splitlines():
        line = " ".join(line.split())
        if re.match(r"outcome\s+paper(?:_value)?\s+code\b", line):
            comparison = True
            continue
        labels = list(LABEL.finditer(line))
        if not labels:
            comparison = False
        for index, label in enumerate(labels):
            name = label.group()
            prefix = line[:label.start()].strip()
            end = labels[index + 1].start() if index + 1 < len(labels) else len(line)
            text = numeric_text(line[label.end():end]).lstrip(" ]:=|,")
            text = re.sub(r"(?<=[+-])\s+(?=[\d.])", "", text)
            final = bool(re.search(r"\bfinal\s*[:=-]?$", prefix))
            fields = [field for field in COEFFICIENT_FIELD.finditer(text)
                      if not re.search(r"\b(?:paper|printed|rounded)\s+$", text[:field.start()])]
            if final and NUMBER.match(text):
                values = [logged_number(text)]
                priority = 3
            elif fields:
                values = [logged_number(text[field.end():]) for field in fields]
                priority = 2 if any(field[1].startswith("code") for field in fields) else 1
            elif comparison and not prefix:
                cells = text.split()
                values = [logged_number(cells[1]) if len(cells) > 1 else None]
                priority = 2
            elif final or (NUMBER.match(text) and not re.search(r"\b(?:paper|rounded)\b", prefix)):
                values = [logged_number(text)]
                priority = 0
            else:
                continue
            if final:
                priority = 3
            if priority == 3 and priorities.get(name) == 3:
                results[name].extend(values)
            elif priority >= priorities.get(name, -1):
                results[name] = values
                priorities[name] = priority
    return results


def check_execution(log: str, estimates: dict[str, Decimal], errors: list[str]) -> set[str]:
    if not re.search(r"\b(?:raw[_ -]data|replication_package\.zip|acs|longrun_20002017_acs\.dta)\b", log):
        errors.append("execution_log.txt must identify the raw inputs")
    if not re.search(r"\btable2\.do\b", log):
        errors.append("execution_log.txt must identify the translated estimation do-file")
    for section, cues in (
        ("implementation", r"\b(?:translat\w*|regress\w*|ols|least.squares|solved|ran|fitted|estimated)\b"),
        ("samples", r"\b(?:samples?|missing\w*|restrict\w*|exclud\w*|retain\w*|filter\w*|drop\w*|kept|complete.cases?)\b"),
    ):
        descriptions = re.findall(rf"^\s*{section}:[ \t]*(.*)$", log, re.M)
        present = any(map(meaningful, descriptions)) or any(
            re.search(cues, line) and meaningful(re.sub(cues, "", line).strip(" :=-"))
            for line in log.splitlines()
        )
        if not present:
            errors.append(f"execution_log.txt must describe the {section}")
    results = logged_results(log)
    found = set()
    for outcome, estimate in estimates.items():
        values = results.get(outcome.casefold(), [])
        if values and all(value is not None and (export_agrees(value, estimate, outcome)
                                                 or export_agrees(estimate, value, outcome)) for value in values):
            found.add(outcome)
        else:
            errors.append(f"execution_log.txt: missing or inconsistent computed result for {outcome!r}")
    return found


def read_table(match_csv: Path, errors: list[str]) -> list[dict[str, str]]:
    if not match_csv.is_file():
        return []
    try:
        with match_csv.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh, strict=True)
            if reader.fieldnames != list(MATCH_COLUMNS):
                errors.append("coefficient_matches.csv has wrong header")
                return []
            rows = list(reader)
    except (csv.Error, UnicodeError) as exc:
        errors.append(f"invalid coefficient_matches.csv: {exc}")
        return []

    if len(rows) != len(OUTCOMES):
        errors.append("coefficient_matches.csv must contain one row per scored outcome")
    row_outcomes = [(row.get("outcome") or "") for row in rows]
    if set(row_outcomes) != set(OUTCOMES):
        errors.append("coefficient_matches.csv outcome set does not match scored outcomes")
    for row in rows:
        if None in row or None in row.values():
            errors.append(f"coefficient_matches.csv wrong number of fields for {row.get('outcome')!r}")
        if (row.get("is_match") or "").strip().lower() not in {"true", "false"}:
            errors.append(f"coefficient_matches.csv invalid is_match for {row.get('outcome')!r}")
    return rows


def score(output_dir: Path, reference_dir: Path) -> dict[str, Any]:
    gold_coeffs, oracle = references(reference_dir)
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

    sub_paper = load_json(output_dir / "paper_coefficients.json", errors)
    sub_code = load_json(output_dir / "code_coefficients.json", errors)
    sub_verdict = load_json(output_dir / "verdict.json", errors)
    check_target(sub_paper, errors)
    check_repairs(load_json(output_dir / "repair_log.json", errors), errors)
    match_rows = read_table(output_dir / "coefficient_matches.csv", errors)
    log_file = output_dir / "execution_log.txt"
    log = log_file.read_text(encoding="utf-8", errors="replace").casefold() if log_file.is_file() else ""

    paper_coeffs = coefficient_map(sub_paper, "paper_coefficients.json", errors)
    code_coeffs = coefficient_map(sub_code, "code_coefficients.json", errors)

    details = []
    estimates = {}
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
                paper_ok = (to_decimal(paper_item["paper_estimate"]) == to_decimal(gold_item["paper_estimate"])
                            and paper_item.get("paper_estimate_decimals") == gold_item["paper_estimate_decimals"]
                            and display_agrees(paper_item))
                if not paper_ok:
                    errors.append(f"paper_coefficients.json wrong estimate, display or precision for {outcome!r}")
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
            if rounded_code_decimal is not None:
                value = to_decimal(code_item["code_estimate"])
                estimates[outcome] = value
                distance = min(abs(value - variant) for variant in oracle[outcome])
                oracle_distance = float(distance)
                oracle_ok = distance <= TOLERANCES[outcome]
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
                "csv_code_agrees": False,
                "source_consistent": False,
                "oracle_match": oracle_ok,
                "oracle_distance": oracle_distance,
                "rounded_code": rounded_code,
                "rounded_code_decimal": rounded_code_decimal,
                "gold_paper_estimate": gold_item.get("paper_estimate"),
            }
        )

    logged = check_execution(log, estimates, errors)
    check_match_csv(match_rows, gold_coeffs, code_coeffs, log,
                    {detail["outcome"]: detail for detail in details}, errors)
    for detail in details:
        detail["logged_estimate"] = detail["outcome"] in logged
        detail.pop("rounded_code_decimal")

    total = len(gold_coeffs)
    match_rate = code_matches / total if total else 0.0
    expected_verdict = verdict_from_rate(match_rate)
    verdict_correct = False

    if sub_verdict is not None:
        verdict_correct = (
            sub_verdict["matched"] == code_matches
            and sub_verdict["total"] == total
            and math.isclose(sub_verdict["match_rate"], match_rate, abs_tol=1e-12)
            and sub_verdict["verdict"] == expected_verdict
        )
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
        "csv_estimate_agreement": sum(detail["csv_code_agrees"] for detail in details) / total,
        "logged_estimate_agreement": len(logged) / total,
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
    json.dump(report, sys.stdout, indent=2, sort_keys=True, allow_nan=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
