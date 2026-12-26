"""Score a ZDOCK interface table against the verifier's reference (v1.1's
scripts/score_zdock_interface.py, ported).

All or nothing, as in v1.1: the table scores 1 when every check passes and 0 otherwise.

- The six columns `Pose Rank (ZDOCK)`, `Overlap Score`, `Fnat`, `IRMSD`, `Final Score` and
  `Final Rank` are present with exact spelling; other columns and any column or row order are
  allowed; a duplicated column name takes its last value (csv.DictReader's rule).
- Exactly 10 data rows (blank lines are skipped), whose pose ids are the integers 1 to 10, each once
  (`1`, `1.0` and `1e0` are the same id).
- Per pose, against the reference: each metric within two-place rounding plus numerical
  slack, and Final Rank equal. Final Score must also agree with the submitted components
  within their combined reporting precision.
- The submitted Final Rank follows the submitted Final Score: a pose ranked above another must
  not have a lower Final Score beyond display rounding. A display tie does not relax
  the exact-rank check.

Changes from v1.1:

- The numerical checks distinguish the specified metric from a different atom selection
  and reject inconsistent score calculations even when ranks are unchanged.
- The rank-follows-score check is new: v1.1 compared ranks with the reference only, so the
  Final Scores of two poses could be swapped under unchanged ranks.
- The encoding follows the byte-order mark: UTF-8 with or without one, UTF-16 (either byte
  order) with one; v1.1 read UTF-8 only, so a UTF-16 table scored 0.
- Every malformed table (bytes that do not decode, a CSV syntax error, a row with more fields
  than the header) is a failure with its reason; v1.1 caught them with a catch-all. The
  reference is the verifier's own copy; an unusable reference raises, which is a verifier error.
"""

from __future__ import annotations

import codecs
import csv
import decimal
import io
import math

REQUIRED_COLUMNS = (
    "Pose Rank (ZDOCK)",
    "Overlap Score",
    "Fnat",
    "IRMSD",
    "Final Score",
    "Final Rank",
)

WEIGHTS = {"Overlap Score": 0.3, "Fnat": 0.5, "IRMSD": -0.02}
TOLERANCES = dict.fromkeys((*WEIGHTS, "Final Score"), 0.00501)
FORMULA_SLACK = 1e-6
FLOAT_SLACK = 1e-12
EXPECTED_ROW_COUNT = 10
MAX_FAILURES_REPORTED = 40


class CandidateError(Exception):
    """The delivered table cannot be read as a CSV table."""


class ReferenceUnusable(Exception):
    """The verifier's own reference is broken: a verifier error, never a score."""


def decode(raw: bytes) -> str:
    """The text of a CSV, by its byte-order mark; CandidateError when it does not decode."""
    if raw.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    else:
        encoding = "utf-8"
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError as exc:
        raise CandidateError(f"the file is not {encoding} text: {exc.reason} at byte {exc.start}") from exc


def read_table(text: str) -> tuple[list[dict[str, str]], list[str]]:
    """Rows as dicts of stripped values and the header, as v1.1's csv.DictReader read them.

    A row with fewer fields than the header leaves the rest empty; one with more fields raises
    CandidateError (in v1.1 it crashed the scorer's strip(), which its catch-all scored 0).
    """
    try:
        records = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        raise CandidateError(f"CSV syntax error: {exc}") from exc
    if not records:
        return [], []
    header, rows = records[0], []
    for number, record in enumerate(records[1:], start=2):
        if record == []:
            continue
        if len(record) > len(header):
            raise CandidateError(f"CSV record {number} has {len(record)} fields, the header {len(header)}")
        row = dict(zip(header, record))
        for name in header[len(record):]:
            row[name] = ""
        rows.append({key: value.strip() for key, value in row.items()})
    return rows, header


def _parse_float(value: str, *, field: str, row_label: str) -> float:
    try:
        parsed = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{row_label}: {field} is not numeric: {value[:40]!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{row_label}: {field} is not finite: {value[:40]!r}")
    return parsed


def _rounding(value: float) -> float:
    """Half a decimal unit, ignoring padding and float noise, capped at two-place rounding."""
    exponent = decimal.Decimal(format(value, ".15g")).as_tuple().exponent
    return 0.5 * 10.0 ** min(-2, exponent)


def _formula_error(values: dict[str, float]) -> tuple[float, float]:
    predicted = sum(weight * values[field] for field, weight in WEIGHTS.items())
    rounding = sum(abs(weight) * _rounding(values[field]) for field, weight in WEIGHTS.items())
    score = values["Final Score"]
    return abs(score - predicted), rounding + _rounding(score) + FORMULA_SLACK


def _parse_int(value: str, *, field: str, row_label: str) -> int:
    parsed = _parse_float(value, field=field, row_label=row_label)
    if int(parsed) != parsed:
        raise ValueError(f"{row_label}: {field} is not an integer: {value[:40]!r}")
    return int(parsed)


def load_reference(text: str) -> dict[int, dict[str, float]]:
    """The reference table by pose id; ReferenceUnusable when it is not ten complete rows."""
    try:
        rows, header = read_table(text)
    except CandidateError as exc:
        raise ReferenceUnusable(str(exc)) from exc
    missing = [column for column in REQUIRED_COLUMNS if column not in header]
    if missing or len(rows) != EXPECTED_ROW_COUNT:
        raise ReferenceUnusable(f"reference: missing columns {missing} or {len(rows)} rows")
    reference: dict[int, dict[str, float]] = {}
    try:
        for row in rows:
            pose = _parse_int(row["Pose Rank (ZDOCK)"], field="Pose Rank (ZDOCK)", row_label="reference")
            reference[pose] = {
                "Final Rank": _parse_int(row["Final Rank"], field="Final Rank", row_label="reference"),
                **{field: _parse_float(row[field], field=field, row_label="reference") for field in TOLERANCES},
            }
            residual, allowance = _formula_error(reference[pose])
            if residual > allowance:
                raise ReferenceUnusable(f"reference pose {pose}: inconsistent Final Score")
    except ValueError as exc:
        raise ReferenceUnusable(str(exc)) from exc
    if set(reference) != set(range(1, EXPECTED_ROW_COUNT + 1)):
        raise ReferenceUnusable(f"reference pose ids {sorted(reference)}")
    if sorted(row["Final Rank"] for row in reference.values()) != list(range(1, EXPECTED_ROW_COUNT + 1)):
        raise ReferenceUnusable("reference ranks are not 1 to 10")
    return reference


def evaluate(raw: bytes, reference: dict[int, dict[str, float]]) -> dict:
    """The JSON-safe score payload of a delivered table's bytes."""
    try:
        rows, columns = read_table(decode(raw))
    except CandidateError as exc:
        return _result([str(exc)])

    failures: list[str] = []
    missing = [column for column in REQUIRED_COLUMNS if column not in columns]
    if missing:
        failures.append(f"output missing required columns: {missing}")
    if len(rows) != EXPECTED_ROW_COUNT:
        failures.append(f"output row count {len(rows)} != {EXPECTED_ROW_COUNT}")
    if failures:
        return _result(failures)

    try:
        output_by_pose = {
            _parse_int(row["Pose Rank (ZDOCK)"], field="Pose Rank (ZDOCK)", row_label="output"): row for row in rows
        }
    except ValueError as exc:
        return _result([str(exc)])
    if len(output_by_pose) != EXPECTED_ROW_COUNT:
        failures.append("output contains duplicate pose ranks")
    if set(output_by_pose) != set(reference):
        failures.append(
            f"output pose ranks do not match reference: expected {sorted(reference)}, got {sorted(output_by_pose)[:20]}"
        )
    if failures:
        return _result(failures)

    checked_values = 0
    matches = dict.fromkeys((*TOLERANCES, "Final Rank", "formula"), 0)
    max_residual = None
    submitted: dict[int, tuple[int, tuple[float, float]]] = {}
    for pose in sorted(reference):
        expected, row, label = reference[pose], output_by_pose[pose], f"pose {pose}"
        rank = None
        metrics = {}
        try:
            rank = _parse_int(row["Final Rank"], field="Final Rank", row_label=f"output {label}")
        except ValueError as exc:
            failures.append(str(exc))
        else:
            checked_values += 1
            if rank != expected["Final Rank"]:
                failures.append(f"{label}: Final Rank {rank} != {expected['Final Rank']}")
            else:
                matches["Final Rank"] += 1
        for field, tolerance in TOLERANCES.items():
            try:
                observed = _parse_float(row[field], field=field, row_label=f"output {label}")
            except ValueError as exc:
                failures.append(str(exc))
                continue
            checked_values += 1
            metrics[field] = observed
            difference = abs(observed - expected[field])
            if difference > tolerance + FLOAT_SLACK:
                failures.append(f"{label}: {field} diff {difference:.6g} exceeds tolerance {tolerance}")
            else:
                matches[field] += 1
        if len(metrics) == len(TOLERANCES):
            residual, allowance = _formula_error(metrics)
            max_residual = max(max_residual or 0.0, residual)
            if residual > allowance:
                failures.append(f"{label}: Final Score formula residual {residual:.6g} exceeds {allowance:.6g}")
            else:
                matches["formula"] += 1
        if rank is not None and "Final Score" in metrics:
            score = metrics["Final Score"]
            submitted[pose] = (rank, (score, _rounding(score)))

    for upper, (upper_rank, (upper_score, upper_rounding)) in sorted(submitted.items()):
        for lower, (lower_rank, (lower_score, lower_rounding)) in sorted(submitted.items()):
            if upper_rank < lower_rank and upper_score + upper_rounding < lower_score - lower_rounding:
                failures.append(
                    f"pose {upper} has Final Rank {upper_rank} above pose {lower} (rank {lower_rank}) "
                    f"but a lower Final Score ({upper_score!r} < {lower_score!r})"
                )
    result = _result(failures, checked_values=checked_values)
    result["diagnostics"] = {
        "matching_rows": matches,
        "max_formula_residual": max_residual if max_residual != math.inf else None,
    }
    return result


def _result(failures: list[str], *, checked_values: int = 0) -> dict:
    return {
        "reward": 0.0 if failures else 1.0,
        "passed": not failures,
        "failures": failures[:MAX_FAILURES_REPORTED],
        "failure_count": len(failures),
        "checked_values": checked_values,
    }
