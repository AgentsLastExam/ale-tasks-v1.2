"""Score difficulty_element_log.xlsx against the reference (assets/reference.json).

Based on v1.1's scripts/verify_outputs.py (2e91edd). Kept from v1.1: the first row is the
header, which must name the four instructed columns and nothing else; there must be exactly 8
non-blank element rows; credited_value is read as a number rounded to 0.1; the column must sum
to 7.0-7.2 inclusive; and the 8 (FIG_code, credited_value) pairs must equal the reference's in
order. The score is 1 or 0.

Changed:
- The workbook's first worksheet is read, where the instruction says the table goes, and the
  four columns are found by their header names, in any order. v1.1 read the active sheet and
  required the names in the listed order, neither of which its instruction said.
- The reference lists the elements in the order the video shows them (assets/reference.json
  gives the times). v1.1's key put the flair third, before the helicopter (A340) and the
  straddle cut (A148). The flair row accepts A309 or A319: both are Flair elements worth 0.9,
  and the footage does not settle which of the two was performed.
- FIG codes are compared with all whitespace removed and in upper case, so the Code of Points'
  own printed form "A 309" counts.
- Empty header cells (a styled but empty E1) are ignored. A non-blank cell in a column without
  one of the four names still fails, as a fifth column did in v1.1.
- A missing output, a directory, or a file that is not a readable XLSX scores 0 with a reason,
  where v1.1 raised.
- The two instructed columns v1.1 never checked are checked for consistency, not against the
  reference. element_name must be non-blank. meets_minimum_standard must read as yes or no and
  agree with credited_value: yes exactly when the value is above 0, since the Code of Points
  (4.5, 4.7) gives no value to an element below its minimum requirement. Accepted spellings:
  a boolean, the number 1 or 0, or text that, ignoring case, surrounding whitespace and a
  final full stop, is one of YES_WORDS or NO_WORDS.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

EXPECTED_HEADER = (
    "element_name",
    "FIG_code",
    "credited_value",
    "meets_minimum_standard",
)
EXPECTED_ROW_COUNT = 8
MIN_TOTAL = Decimal("7.0")
MAX_TOTAL = Decimal("7.2")
TENTH = Decimal("0.1")

YES_WORDS = {"y", "yes", "true", "t", "1", "1.0", "met", "meets", "pass", "passed", "ok", "✓", "✔"}
NO_WORDS = {"n", "no", "false", "f", "0", "0.0", "not met", "unmet", "does not meet", "fail",
            "failed", "✗", "✘"}


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _code(value: Any) -> str:
    """A FIG code without any whitespace, in upper case."""
    return "" if _is_blank(value) else re.sub(r"\s+", "", str(value)).upper()


def _credit(value: Any) -> Decimal:
    if _is_blank(value) or isinstance(value, bool):
        raise ValueError(f"credited_value is not a number: {value!r}")
    try:
        number = Decimal(str(value).strip())
        if not number.is_finite():
            raise ValueError
        return number.quantize(TENTH)
    except (InvalidOperation, ValueError):
        raise ValueError(f"credited_value is not a number: {str(value)[:40]!r}") from None


def _flag(value: Any) -> bool | None:
    """meets_minimum_standard as yes (True) or no (False); None when it reads as neither."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return {1: True, 0: False}.get(value)
    if isinstance(value, str):
        text = re.sub(r"\s+", " ", value.strip().lower()).rstrip(".")
        if text in YES_WORDS:
            return True
        if text in NO_WORDS:
            return False
    return None


def _read_rows(path: Path) -> list[list[Any]]:
    workbook = load_workbook(path, data_only=True)
    if not workbook.worksheets:
        return []
    rows = [list(row) for row in workbook.worksheets[0].iter_rows(values_only=True)]
    while rows and all(_is_blank(cell) for cell in rows[-1]):
        rows.pop()
    return rows


def _parse(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"ok": False, "reason": "missing output"}
    if not path.is_file():
        return {"ok": False, "reason": "output is not a file"}
    try:
        rows = _read_rows(path)
    except Exception as error:  # noqa: BLE001 - any file openpyxl cannot read scores 0
        return {"ok": False, "reason": f"unreadable workbook: {type(error).__name__}"}
    if not rows:
        return {"ok": False, "reason": "workbook is empty"}

    header = ["" if cell is None else str(cell).strip() for cell in rows[0]]
    named = [h for h in header if h != ""]
    if sorted(named) != sorted(EXPECTED_HEADER):  # each of the four names once, nothing else
        return {"ok": False, "reason": "header mismatch", "expected_header": list(EXPECTED_HEADER),
                "actual_header": [h[:60] for h in named[:10]]}
    columns = [header.index(name) for name in EXPECTED_HEADER]

    data_rows = [row for row in rows[1:] if any(not _is_blank(cell) for cell in row)]
    for index, row in enumerate(data_rows, start=1):
        if any(not _is_blank(cell) for i, cell in enumerate(row) if i not in columns):
            return {"ok": False, "reason": "data outside the four columns", "row_index": index}
    if len(data_rows) != EXPECTED_ROW_COUNT:
        return {"ok": False, "reason": "row_count_mismatch", "expected_rows": EXPECTED_ROW_COUNT,
                "actual_rows": len(data_rows)}

    parsed, total = [], Decimal("0.0")
    for index, row in enumerate(data_rows, start=1):
        name, code, value, flag = (row[i] if i < len(row) else None for i in columns)
        try:
            credit = _credit(value)
        except ValueError as error:
            return {"ok": False, "reason": str(error), "row_index": index}
        if _is_blank(name):
            return {"ok": False, "reason": "element_name is blank", "row_index": index}
        meets = _flag(flag)
        if meets is None:
            return {"ok": False, "reason": "meets_minimum_standard is not yes or no",
                    "row_index": index, "value": str(flag)[:40]}
        if meets != (credit > 0):
            return {"ok": False, "reason": "meets_minimum_standard disagrees with credited_value",
                    "row_index": index, "credited_value": float(credit)}
        parsed.append((_code(code), credit))
        total += credit
    return {"ok": True, "pairs": parsed, "credited_total": total}


def load_reference(path: Path) -> list[tuple[set[str], Decimal]]:
    elements = json.loads(path.read_text(encoding="utf-8"))["elements"]
    reference = [({_code(code) for code in element["codes"]}, _credit(element["value"]))
                 for element in elements]
    if len(reference) != EXPECTED_ROW_COUNT:
        raise RuntimeError(f"reference has {len(reference)} elements")
    return reference


def score_output(output: Path, reference_path: Path) -> dict[str, Any]:
    reference = load_reference(reference_path)
    agent = _parse(output)
    if not agent["ok"]:
        return {"score": 0.0, **{k: v for k, v in agent.items() if k != "ok"}}

    total = agent["credited_total"]
    if total < MIN_TOTAL or total > MAX_TOTAL:
        return {"score": 0.0, "reason": "credited_total out of range", "credited_total": float(total)}

    for index, ((code, credit), (codes, expected)) in enumerate(zip(agent["pairs"], reference), start=1):
        if code not in codes or credit != expected:
            return {"score": 0.0, "reason": "ordered_match_failed", "mismatch_index": index,
                    "agent_row": [code[:20], float(credit)],
                    "reference_row": ["/".join(sorted(codes)), float(expected)],
                    "credited_total": float(total)}
    return {"score": 1.0, "reason": "pass", "credited_total": float(total),
            "row_count": len(agent["pairs"])}
