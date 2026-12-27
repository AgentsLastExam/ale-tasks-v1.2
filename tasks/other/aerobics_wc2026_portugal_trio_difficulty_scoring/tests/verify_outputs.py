"""Score the first worksheet against the private chronological reference.

An ordered match needs the FIG code and credit, a compatible movement name and a
consistent minimum-standard flag. Match each element at most once, in video order.
The total is a separate cross-check, with allowances for the disputed hold and
the two late rotations. A lone coincidence cannot establish a sequence.
"""

from __future__ import annotations

import json
import re
import unicodedata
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
STORAGE_NOISE = Decimal("1e-9")
LOWER_ROTATION = {"B589": "B588", "B5118": "B5117"}
MOVEMENT_FAMILY = {lower: base for base, lower in LOWER_ROTATION.items()}
MOVEMENT_FAMILY["A319"] = "A309"

MOVEMENTS = {
    "B469": r"(?:off\s*axis|off\s*axial|oaj|oa jump)",
    "A270": r"(?:planche|planch|pl\s+.*wenson)",
    "A340": r"(?:helicopter|heli|copter)",
    "A148": r"(?:stradd?le\s*cut|strad\s+cut|cut\s+(?:in\s+)?straddle)",
    "A309": r"(?:air\s*)?fl(?:air|are)s?",
    "B589": r"(?:pike|piked|pikejump)",
    "A157": r"(?:hi(?:gh)?\s*v|explosive\s+v)",
    "B5118": r"(?:straddlejump|strad(?:dled?)?\b.*\b(?:jump|jmp|leap)|jump\b.*\bstraddle)",
}

ROTATIONS = {
    "B469": (540,), "A340": (360, 360), "A148": (180,),
    "A309": (180, 360), "B589": (360, 180), "A157": (180,), "B5118": (360,),
    "B588": (180, 180), "B5117": (180,),
}
ANGLES = {"half": 180, "1/2": 180, "0.5": 180, "full": 360, "1/1": 360,
          "1 1/2": 540, "3/2": 540, "1.5": 540, "one and a half": 540,
          "one and half": 540, "one and one half": 540, "1 and 1/2": 540, "1 and a half": 540,
          "double": 720, "2/1": 720, "2": 720}
ANGLE_PATTERN = re.compile(
    r"(?<![\w./])(" + "|".join(map(re.escape, sorted(ANGLES, key=len, reverse=True)))
    + r"|\d{2,3})(?:\s*(?:°|deg(?:rees?)?))?\s*(?:airborne\s+)?(turn|twist)s?\b"
)

YES_WORDS = {"y", "yes", "true", "t", "1", "1.0", "met", "meets", "pass", "passed", "ok", "✓", "✔"}
NO_WORDS = {"n", "no", "false", "f", "0", "0.0", "not met", "unmet", "does not meet", "fail",
            "failed", "✗", "✘"}


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _header(value: Any) -> str:
    text = unicodedata.normalize("NFKC", "" if value is None else str(value)).strip().casefold()
    return re.sub(r"[\s_\-‐‑–—]+", "_", text)


def _code(value: Any) -> str:
    """Read one code, preserving its family and digits. Never pick from alternatives."""
    text = unicodedata.normalize("NFKC", str(value)).upper()
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"^(?:FIG[:.#_-]*)?(?:CODE[:.#_-]*)?(?:NO[:.#_-]*)?", "", text)
    match = re.fullmatch(r"([A-Z])[:._\-‐‑–—]*([0-9]{3,4})(?:\.0+)?[.,;]?", text)
    return "".join(match.groups()) if match else ""


def _credit(value: Any) -> Decimal:
    if isinstance(value, str):
        text = unicodedata.normalize("NFKC", value).strip().casefold()
        match = re.fullmatch(r"(\+?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+))\s*(?:pts?\.?|points?)?", text)
        value = match.group(1).replace(",", ".") if match else None
    if not isinstance(value, (float, int, str)) or isinstance(value, bool):
        raise ValueError("credited_value is not a number")
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number < 0:
            raise ValueError
        rounded = number.quantize(TENTH)
    except (InvalidOperation, ValueError):
        raise ValueError("credited_value is not a valid number") from None
    if abs(number - rounded) > STORAGE_NOISE:
        raise ValueError("credited_value is not in tenths")
    return rounded


def _name_matches(name: Any, code: str) -> bool:
    """Recognize the principal movement and reject common explicit variant conflicts."""
    text = unicodedata.normalize("NFKC", str(name).replace("½", " 1/2")).casefold()
    text = text.replace("&", " and ")
    text = re.sub(r"[\s_\-‐‑–—]+", " ", text.replace("⁄", "/"))
    text = re.sub(r"(?<=\d) */ *(?=\d)", "/", text)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    words = re.sub(r"[^a-z0-9]+", " ", text)
    family = MOVEMENT_FAMILY.get(code, code)
    if family not in MOVEMENTS:
        raise RuntimeError(f"No movement check for reference code {code}")
    found = {key for key, pattern in MOVEMENTS.items() if re.search(rf"\b{pattern}\b", words)}
    if found != {family}:
        return False
    if re.search(r"\b(?:to|into|lands? in) (?:a |the )?(?:vertical |frontal )?split\b", words):
        return False
    if code != "A270" and re.search(r"\bwenson\b", words):
        return False
    if code == "A270" and re.search(r"\b(?:frontal split|legs together) planche\b", words):
        return False
    if code == "A157":
        if re.search(r"\b(?:reverse (?:tuck )?cut|static)\b", words):
            return False
        if re.fullmatch(r"hi(?:gh)?\s*v support", words.strip()):
            return False
    air_flair = re.search(r"\bair\s*fl(?:air|are)s?\b", words)
    if code == "A309" and air_flair:
        return False
    rotations = ANGLE_PATTERN.findall(text)
    if code == "A319" and rotations and not air_flair:
        return False
    if code in ROTATIONS and rotations:
        expected = ROTATIONS[code]
        turns = [ANGLES[angle] if angle in ANGLES else int(angle) for angle, _ in rotations]
        if len(expected) == 2 and len(turns) == 1:
            component = expected[0] if rotations[0][1] == "turn" else expected[1]
            if code == "B588" and rotations[0][1] == "turn":
                return turns[0] == component
            return turns[0] in (component, sum(expected))
        if len(expected) == 2 and len(turns) == 2:
            if rotations[0][1] != rotations[1][1]:
                return tuple(turns if rotations[0][1] == "turn" else turns[::-1]) == expected
            return sorted(turns) == sorted(expected)
        return all(angle in (*expected, sum(expected)) for angle in turns)
    return True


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
    workbook = load_workbook(path, data_only=True, keep_links=False)
    if not workbook.worksheets:
        return []
    rows = [list(row) for row in workbook.worksheets[0].iter_rows(values_only=True)]
    formulas = load_workbook(path, data_only=False, keep_links=False)
    for row in formulas.worksheets[0].iter_rows():
        for cell in row:
            if cell.data_type == "f" and _is_blank(rows[cell.row - 1][cell.column - 1]):
                rows[cell.row - 1][cell.column - 1] = MissingResult(cell.coordinate)
    while rows and all(_is_blank(cell) for cell in rows[-1]):
        rows.pop()
    return rows


class MissingResult:
    def __init__(self, address: str):
        self.address = address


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

    for cell in rows[0]:
        if isinstance(cell, MissingResult):
            return {"ok": False, "reason": "formula has no saved value", "cell": cell.address}
    header = [_header(cell) for cell in rows[0]]
    required = [_header(name) for name in EXPECTED_HEADER]
    named = [h for h in header if h != ""]
    if sorted(named) != sorted(required):  # each of the four names once, nothing else
        return {"ok": False, "reason": "header mismatch", "expected_header": list(EXPECTED_HEADER),
                "actual_header": [h[:60] for h in named[:10]]}
    columns = [header.index(name) for name in required]

    data_rows = [row for row in rows[1:] if any(not _is_blank(cell) for cell in row)]
    parsed = []
    problems = []
    for index, row in enumerate(data_rows, start=1):
        if any(not _is_blank(cell) for pos, cell in enumerate(row) if pos not in columns):
            problems.append({"reason": "data outside the four columns", "row_index": index})
        for cell in row:
            if isinstance(cell, MissingResult):
                problems.append({"reason": "formula has no saved value", "cell": cell.address,
                                 "row_index": index})
        name, code, value, flag = (row[pos] for pos in columns)
        try:
            credit = _credit(value)
        except ValueError as error:
            problems.append({"reason": str(error), "row_index": index})
            credit = None
        if _is_blank(name):
            problems.append({"reason": "element_name is blank", "row_index": index})
        meets = _flag(flag)
        if meets is None:
            problems.append({"reason": "meets_minimum_standard is not yes or no",
                             "row_index": index, "value": str(flag)[:40]})
        elif credit is not None and meets != (credit > 0):
            problems.append({"reason": "meets_minimum_standard disagrees with credited_value",
                             "row_index": index, "credited_value": float(credit)})
        parsed.append((_code(code), credit, name))
    return {"ok": True, "rows": parsed, "problems": problems}


def load_reference(path: Path) -> list[tuple[set[str], Decimal]]:
    elements = json.loads(path.read_text(encoding="utf-8"))["elements"]
    reference = [({_code(code) for code in element["codes"]}, _credit(element["value"]))
                 for element in elements]
    if len(reference) != EXPECTED_ROW_COUNT:
        raise RuntimeError(f"reference has {len(reference)} elements")
    if any(not codes or "" in codes for codes, _ in reference):
        raise RuntimeError("reference contains an invalid code")
    return reference


def _accepted_pairs(codes: set[str], expected: Decimal) -> set[tuple[str, Decimal]]:
    pairs = {(code, expected) for code in codes}
    if "A270" in codes:
        pairs.add(("A270", Decimal(0)))
    for code in codes & LOWER_ROTATION.keys():
        reduced = expected - TENTH
        pairs.update(((code, reduced), (LOWER_ROTATION[code], reduced)))
    return pairs


def score_output(output: Path, reference_path: Path) -> dict[str, Any]:
    reference = load_reference(reference_path)
    agent = _parse(output)
    if not agent["ok"]:
        return {"score": 0.0, **{k: v for k, v in agent.items() if k != "ok"}}

    rows = agent["rows"]
    allowed = [_accepted_pairs(codes, expected) for codes, expected in reference]
    matches = [(code, credit) in pairs for (code, credit, _), pairs in zip(rows, allowed)]
    problems = agent["problems"]
    invalid = {problem["row_index"] for problem in problems}

    # LCS on valid rows, keeping the reductions for that alignment only. Prefer the
    # larger permitted reduction on ties. Extra/invalid rows still count in precision.
    best = [(0, Decimal(0))] * (len(reference) + 1)
    for index, (code, credit, name) in enumerate(rows, start=1):
        if index in invalid or not any((code, credit) in pairs for pairs in allowed):
            continue
        if not _name_matches(name, code):
            problems.append({"reason": "element_name does not identify the coded movement",
                             "row_index": index})
            continue
        previous = best.copy()
        for j, (pairs, (_, expected)) in enumerate(zip(allowed, reference), start=1):
            best[j] = max(previous[j], best[j - 1])
            if (code, credit) in pairs:
                count, reduction = previous[j - 1]
                best[j] = max(best[j], (count + 1, reduction + expected - credit))

    matched, reductions = best[-1]
    f1 = Decimal(2 * matched) / (len(rows) + len(reference))
    total = (sum((credit for _, credit, _ in rows), Decimal(0))
             if all(credit is not None for _, credit, _ in rows) else None)
    total_ok = (len(rows) == len(reference) and total is not None
                and MIN_TOTAL <= total + reductions <= MAX_TOTAL)
    score = Decimal("0.9") * f1 + Decimal("0.1") * total_ok if matched >= 2 else Decimal(0)
    report = {"score": float(round(score, 3)), "ordered_pair_matches": sum(matches),
              "expected_rows": len(reference), "actual_rows": len(rows),
              "matched_elements": matched, "ordered_f1": float(f1),
              "total_credit_awarded": matched >= 2 and total_ok}
    if total is not None:
        report["credited_total"] = float(total)
    if len(rows) != len(reference):
        return {**report, "reason": "row_count_mismatch"}
    if problems:
        return {**report, **problems[0]}
    if not all(matches):
        first = matches.index(False)
        code, credit, _ = rows[first]
        return {**report, "reason": "ordered_match_failed", "mismatch_index": first + 1,
                "agent_row": [code[:20], float(credit)]}
    if not total_ok:
        return {**report, "reason": "credited_total out of range"}
    return {**report, "reason": "pass", "row_count": len(rows)}
