"""Score Final_Output.csv against the independent reference (assets/Expected_Final_Output.csv).

v1.1's rule (scripts/verify_output.py at 2e91edd), kept:
- the CSV gate, any failure of which scores the whole file 0, as the instruction's validity
  rules say: UTF-8 (a byte-order mark is allowed), read with Python's csv module in strict mode;
  exactly the columns Method, Total, CS, JC, NOE/PRE, each once, in any order; exactly five rows
  whose Method, stripped, are Model1 to Model5 in any order; every row as wide as the header;
  every numeric field a float (surrounding spaces and any float notation allowed) that is
  finite and in [0, 1];
- 1/20 of the reward for each of the 20 (Method, column) cells that matches the reference.

Changed from v1.1:
- a cell matches when |candidate - reference| <= 0.001 (the instruction states this
  tolerance). v1.1 compared round(x, 2) bins, which double-rounds: four reference cells lie
  within 1.4e-4 to 3.8e-4 of a bin edge, so the true values written with three decimals lost
  two cells, while values up to 0.0099 away on the far side of an edge passed, and swapping
  the top two Totals (0.65411 and 0.64854, one bin) kept the full score. The 31 full-score
  v1.1 outputs had a reported maximum error of about 2.3e-7. The ranking by Total,
  per-column match counts and maximum absolute error are diagnostics, not separate scores;
- the delivery must be a regular file of at most 1 MB: it is checked with lstat and opened
  with O_NOFOLLOW and O_NONBLOCK, so a link, FIFO, directory or device scores 0 and is never
  followed or waited on;
- the reference is this verifier's own copy, never a file the agent could reach; a reference
  that fails the gate raises, which is a verifier error, not a score.
"""

from __future__ import annotations

import csv
import io
import math
import os
import stat
from pathlib import Path
from typing import Any

COLUMNS = ("Method", "Total", "CS", "JC", "NOE/PRE")
NUMERIC = COLUMNS[1:]
MODELS = ("Model1", "Model2", "Model3", "Model4", "Model5")
TOLERANCE = 1e-3
MAX_BYTES = 1_000_000


class Invalid(ValueError):
    """The CSV breaks the instruction's validity rules: the whole file scores 0."""


def read_delivery(path: Path) -> tuple[bytes | None, str]:
    """The delivery's bytes, or None and why it scores 0."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, "missing_output"
    if not stat.S_ISREG(info.st_mode):
        return None, "not_a_regular_file"
    if info.st_size == 0:
        return None, "empty_output"
    if info.st_size > MAX_BYTES:
        return None, "output_too_large"
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        return None, f"unreadable: {type(error).__name__}"
    with os.fdopen(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, "not_a_regular_file"
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return None, "output_too_large"
    return data, ""


def parse(data: bytes) -> dict[str, dict[str, float]]:
    """{Method: {column: value}} for a valid CSV; Invalid (with the reason) otherwise."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise Invalid(f"not UTF-8: {error.reason} at byte {error.start}") from None
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        headers = reader.fieldnames
        if not headers or len(headers) != len(set(headers)):
            raise Invalid("the header must name each column once")
        if set(headers) != set(COLUMNS):
            raise Invalid(f"columns must be exactly {', '.join(COLUMNS)}; found {headers[:10]}")
        rows = list(reader)
    except csv.Error as error:
        raise Invalid(f"CSV error: {error}") from None
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise Invalid("a row's width does not match the header")
    methods = [row["Method"].strip() for row in rows]
    if len(rows) != 5 or set(methods) != set(MODELS):
        raise Invalid(f"expected one row for each of Model1 to Model5; found {methods[:10]}")
    table: dict[str, dict[str, float]] = {}
    for method, row in zip(methods, rows):
        table[method] = {}
        for column in NUMERIC:
            try:
                value = float(row[column])
            except ValueError:
                raise Invalid(f"{method}/{column}: {row[column][:40]!r} is not a number") from None
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise Invalid(f"{method}/{column}: {row[column][:40]!r} is not a finite number in [0, 1]")
            table[method][column] = value
    return table


def ranking(table: dict[str, dict[str, float]]) -> list[str]:
    return sorted(MODELS, key=lambda method: (-table[method]["Total"], method))


def score(delivery: Path, reference_file: Path) -> dict[str, Any]:
    reference = parse(reference_file.read_bytes())  # Invalid here is a verifier error
    data, reason = read_delivery(delivery)
    if data is None:
        return {"reward": 0.0, "reason": reason}
    try:
        candidate = parse(data)
    except Invalid as error:
        return {"reward": 0.0, "reason": "invalid_csv", "detail": str(error)}
    cells = {}
    matched_by_column = dict.fromkeys(NUMERIC, 0)
    for method in MODELS:
        for column in NUMERIC:
            got, want = candidate[method][column], reference[method][column]
            difference = abs(got - want)
            ok = difference <= TOLERANCE
            matched_by_column[column] += ok
            cells[f"{method}/{column}"] = {"candidate": got, "reference": want, "abs_diff": difference, "match": ok}
    matched = sum(matched_by_column.values())
    return {
        "reward": matched / 20,
        "reason": "all_cells_match" if matched == 20 else "some_cells_differ",
        "matched_cells": matched,
        "matched_by_column": matched_by_column,
        "max_abs_diff": max(cell["abs_diff"] for cell in cells.values()),
        "tolerance": TOLERANCE,
        "ranking": ranking(candidate),
        "reference_ranking": ranking(reference),
        "cells": cells,
    }
