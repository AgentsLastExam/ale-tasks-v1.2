"""Validate the delivered failure-rate table: v1.1's scripts/score_logical_error_rates.py.

Kept from v1.1: the 11 columns in order; exactly one row per (code, p_physical) of the grid,
in any order; n, k, d, num_rounds and num_shots equal to the grid's (num_shots is 5,000);
num_failures an integer from 0 to num_shots; the three rates within a relative 1e-9 of the
notes' formulas applied to the row's own count; and the two count tests: a two-sided Fisher
exact test per row against the reference count at family alpha 0.001 / 60, and Fisher's
combination of the 60 p-values (chi-square with 120 degrees of freedom) at alpha 0.001.

Changed:
- The reference is a 100,000-shot sample per row (assets/reference_counts.csv) and each test
  uses the reference's own shot count; the grid's parameters come from assets/simulation_grid.csv.
  v1.1 compared with one 5,000-shot sample, an atypical one (combined p = 0.0054 against 16
  pooled tables), which rejected about 1% of honest tables.
- Delivered text fails softly: a field longer than 64 characters, an integer with more than
  18 digits before the point or an exponent past that (v1.1's int(Decimal('1e999999999'))
  never returned), bytes that are not UTF-8 and CSV errors are reasons, never exceptions.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from io import StringIO
from typing import Any

from scipy.stats import chi2, fisher_exact

EXPECTED_COLUMNS = [
    "code",
    "n",
    "k",
    "d",
    "p_physical",
    "num_rounds",
    "num_shots",
    "num_failures",
    "p_logical",
    "lfr_per_round",
    "lfr_per_round_per_qubit",
]

GRID_COLUMNS = EXPECTED_COLUMNS[:7]
REFERENCE_COLUMNS = EXPECTED_COLUMNS[:8]
EXACT_INT_FIELDS = ["n", "k", "d", "num_rounds", "num_shots"]
ROW_FAMILY_ALPHA = 0.001
TABLE_ALPHA = 0.001
MAX_FIELD_CHARS = 64
MAX_INTEGER_DIGITS = 18


@dataclass
class TableScore:
    passed: bool
    reasons: list[str]
    row_p_values: dict[str, float] = field(default_factory=dict)
    combined_p: float | None = None
    failures: dict[tuple[str, Decimal], int] = field(default_factory=dict)


def parse_csv(
    data: bytes, label: str, columns: list[str] = EXPECTED_COLUMNS
) -> tuple[list[str], list[dict[str, Any]], list[str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], [], [f"{label}:not_utf8"]
    try:
        reader = csv.DictReader(StringIO(text))
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    except csv.Error as exc:
        return [], [], [f"{label}:csv_error:{str(exc)[:100]}"]
    reasons = []
    if fieldnames != columns:
        reasons.append(f"{label}:column_mismatch")
    if not rows:
        reasons.append(f"{label}:no_rows")
    return fieldnames, rows, reasons


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None  # a missing cell (None) or surplus cells (a list)
    value = value.strip()
    return value if len(value) <= MAX_FIELD_CHARS else None


def _parse_decimal(value: Any, name: str, reasons: list[str], row_key: str) -> Decimal | None:
    raw = _text(value)
    try:
        parsed = Decimal(raw) if raw is not None else None
    except InvalidOperation:
        parsed = None
    if parsed is None or not parsed.is_finite():
        reasons.append(f"invalid_decimal:{row_key}:{name}")
        return None
    return parsed


def _parse_float(value: Any, name: str, reasons: list[str], row_key: str) -> float | None:
    raw = _text(value)
    try:
        parsed = float(raw) if raw is not None else None
    except ValueError:
        parsed = None
    if parsed is None or not math.isfinite(parsed):
        reasons.append(f"invalid_float:{row_key}:{name}")
        return None
    return parsed


def _parse_int(value: Any, name: str, reasons: list[str], row_key: str) -> int | None:
    """An integer written as 267, 267.0 or 2.67e2, as in v1.1, with a bounded size."""
    raw = _text(value)
    try:
        parsed = Decimal(raw) if raw is not None else None
    except InvalidOperation:
        parsed = None
    if parsed is None or not parsed.is_finite():
        reasons.append(f"invalid_integer:{row_key}:{name}")
        return None
    if parsed.adjusted() >= MAX_INTEGER_DIGITS:
        reasons.append(f"integer_too_large:{row_key}:{name}")
        return None
    if parsed != parsed.to_integral_value():
        reasons.append(f"non_integer:{row_key}:{name}")
        return None
    return int(parsed)


def _row_key(row: dict[str, Any], reasons: list[str], label: str) -> tuple[str, Decimal] | None:
    code = _text(row.get("code")) or ""
    if not code:
        reasons.append(f"{label}:missing_code")
        return None
    p_physical = _parse_decimal(row.get("p_physical"), "p_physical", reasons, code)
    if p_physical is None:
        return None
    return code, p_physical


def index_rows(rows: list[dict[str, Any]], label: str, reasons: list[str], grid=None):
    canonical = {}
    if grid is not None:
        canonical = {(code, float(noise)): (code, noise) for code, noise in grid}
        if len(canonical) != len(grid):
            raise RuntimeError("ambiguous binary64 grid keys")
    indexed: dict[tuple[str, Decimal], dict[str, Any]] = {}
    for number, row in enumerate(rows, start=1):
        key = _row_key(row, reasons, f"{label}:row{number}")
        if key is None:
            continue
        key = canonical.get((key[0], float(key[1])), key)
        if key in indexed:
            reasons.append(f"{label}:duplicate_row:{key[0]}:{key[1]}")
            continue
        indexed[key] = row
    return indexed


def _consistent_rate(p_logical: float, rounds: int, logical_qubits: int = 1) -> float:
    if p_logical >= 1.0:
        return 1.0
    if p_logical <= 0.0:
        return 0.0
    exponent = 1.0 / float(rounds * logical_qubits)
    return 1.0 - math.pow(1.0 - p_logical, exponent)


def _close_numeric(actual: float, expected: float) -> bool:
    return abs(actual - expected) <= max(1e-12, abs(expected) * 1e-9)


def load_trusted(grid_bytes: bytes, reference_bytes: bytes):
    """The grid's parameters and the reference counts per (code, p_physical); raises if unusable."""
    reasons: list[str] = []
    _, grid_rows, problems = parse_csv(grid_bytes, "grid", GRID_COLUMNS)
    _, reference_rows, more = parse_csv(reference_bytes, "reference", REFERENCE_COLUMNS)
    if problems or more:
        raise RuntimeError(f"unusable grid or reference: {problems + more}")
    grid = index_rows(grid_rows, "grid", reasons)
    reference = index_rows(reference_rows, "reference", reasons)
    if reasons or len(grid) != 60 or set(grid) != set(reference):
        raise RuntimeError(f"unusable grid or reference: {reasons[:5]}")
    parameters, counts = {}, {}
    for key in grid:
        row_key = f"{key[0]}:{key[1]}"
        parameters[key] = {name: _parse_int(grid[key].get(name), name, reasons, row_key) for name in EXACT_INT_FIELDS}
        shots = _parse_int(reference[key].get("num_shots"), "num_shots", reasons, row_key)
        failures = _parse_int(reference[key].get("num_failures"), "num_failures", reasons, row_key)
        if shots is None or failures is None or not 0 <= failures <= shots or shots <= 0:
            reasons.append(f"reference_counts:{row_key}")
        counts[key] = (shots, failures)
    if reasons:
        raise RuntimeError(f"unusable grid or reference: {reasons[:5]}")
    return parameters, counts


def score_table(agent_bytes: bytes, parameters: dict, reference_counts: dict) -> TableScore:
    reasons: list[str] = []
    _, agent_rows, problems = parse_csv(agent_bytes, "agent")
    if problems:
        return TableScore(False, problems)
    agent = index_rows(agent_rows, "agent", reasons, parameters)
    if reasons:
        return TableScore(False, reasons[:50])

    missing = sorted(set(parameters) - set(agent))
    extra = sorted(set(agent) - set(parameters))
    if missing:
        reasons.append("missing_rows:" + ",".join(f"{code}:{p}" for code, p in missing[:10]))
    if extra:
        reasons.append("extra_rows:" + ",".join(f"{code}:{p}" for code, p in extra[:10]))
    if reasons:
        return TableScore(False, reasons)

    p_values: dict[str, float] = {}
    observations = {}
    for key in sorted(parameters):
        row_key = f"{key[0]}:{key[1]}"
        got = agent[key]
        expected = parameters[key]
        parsed: dict[str, int] = {}
        for name in EXACT_INT_FIELDS:
            value = _parse_int(got.get(name), name, reasons, row_key)
            if value is None:
                continue
            parsed[name] = value
            if value != expected[name]:
                reasons.append(f"{name}_mismatch:{row_key}")

        failures = _parse_int(got.get("num_failures"), "num_failures", reasons, row_key)
        shots, rounds, k = parsed.get("num_shots"), parsed.get("num_rounds"), parsed.get("k")
        p_logical = _parse_float(got.get("p_logical"), "p_logical", reasons, row_key)
        lfr = _parse_float(got.get("lfr_per_round"), "lfr_per_round", reasons, row_key)
        lfr_per_qubit = _parse_float(got.get("lfr_per_round_per_qubit"), "lfr_per_round_per_qubit", reasons, row_key)

        if failures is not None and shots == expected["num_shots"]:
            if not 0 <= failures <= shots:
                reasons.append(f"num_failures_out_of_range:{row_key}")
            else:
                observations[key] = failures
                if p_logical is not None and not _close_numeric(p_logical, failures / shots):
                    reasons.append(f"p_logical_inconsistent:{row_key}")
                reference_shots, reference_failures = reference_counts[key]
                probability = float(
                    fisher_exact(
                        [[failures, shots - failures], [reference_failures, reference_shots - reference_failures]]
                    ).pvalue
                )
                p_values[row_key] = probability
                if probability < ROW_FAMILY_ALPHA / len(parameters):
                    reasons.append(f"failure_distribution_mismatch:{row_key}")

        if p_logical is not None and not 0.0 <= p_logical <= 1.0:
            reasons.append(f"p_logical_out_of_range:{row_key}")
        elif p_logical is not None and rounds == expected["num_rounds"]:
            if lfr is not None and not _close_numeric(lfr, _consistent_rate(p_logical, rounds)):
                reasons.append(f"lfr_formula_inconsistent:{row_key}")
            if (
                lfr_per_qubit is not None
                and k == expected["k"]
                and not _close_numeric(lfr_per_qubit, _consistent_rate(p_logical, rounds, k))
            ):
                reasons.append(f"lfr_per_qubit_formula_inconsistent:{row_key}")

    combined = None
    if p_values:
        statistic = -2.0 * sum(math.log(max(value, 1e-300)) for value in p_values.values())
        combined = float(chi2.sf(statistic, 2 * len(p_values)))
        if combined < TABLE_ALPHA:
            reasons.append("table_failure_distribution_mismatch")
    return TableScore(not reasons, reasons[:50], p_values, combined, observations)
