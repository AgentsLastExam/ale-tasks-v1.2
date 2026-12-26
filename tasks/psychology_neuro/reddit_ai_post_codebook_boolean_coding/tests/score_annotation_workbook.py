"""Score the coded Reddit-post workbook against one human coder's reference.

Kept from v1.1 (scripts/score_annotation_workbook.py at 2e91edd):

- The first sheet is read (input/output_contract.json: "scored_sheet_index": 0); further sheets
  and columns after AR are allowed.
- Gates, each a reward of 0: the file opens as an .xlsx workbook; the row-1 headers of columns
  1-44 equal the staged input's (compared with whitespace collapsed, see below); columns A-E of
  rows 2-96 equal the input's; every cell of F-AR in rows 2-96 is boolean; each of rows 2-96 has
  exactly one focus label in F-H.
- Boolean means blank, the number 1 or 0, TRUE/FALSE, or the text 1/0, true/false, t/f, yes/no
  and, added here, y/n, in any case and with surrounding spaces (v1.1 zeroed a workbook written
  in Y/N). A blank counts as 0.
- Cells are compared after that normalisation.

Changed (decision of the v1.1 rebuild; the reasons are in task.toml's conversion notes):

- Headers: a header cell matches when it equals the input's after stripping and turning every
  run of whitespace into one space, so a workbook whose tool tidied the headers' spacing still
  passes, while a renamed, missing or moved column still fails.
- Reference: v1.1's workbook (assets/ai_addiction_human_annotations_n95.xlsx, unchanged) with
  assets/reference_corrections.tsv applied. Each line there is a cell read against its post and
  the codebook, with the evidence: the cells that at least 90% of 29 reconstructed v1.1 runs coded
  otherwise, the control cells an independent blind recode disputed, and the cells the coder
  coded both ways on the posts that appear twice (rows 18 and 34, rows 20 and 45). "changed"
  takes the corrected value (the post states the code, or nothing in it bears on the code),
  "unscored" leaves the cell out (two readings remain), "kept" keeps v1.1's. A purpose that
  reads two ways leaves the row's whole purpose block out (rows 34 and 86). Row 76 (AIA075), a
  verbatim copy of row 67's post (AIA066) that the coder left uncoded, takes row 67's corrected
  codes and unscored cells.
- Rows left out of agreement: 25 and 82, which the coder left nearly uncoded, and 30 and 95, whose posts have
  no body text (the coder saw images the workbook does not hold).
- Columns left out of reference agreement: I, U, AA, AI and the AM section heading.
  Check the submission's logic independently, even where agreement is not measurable.
- Purpose (AN-AR; AO and AP are subcodes of AN): where the reference marks one of AN, AQ and AR,
  every cell is compared as above. Where it marks more than one, the codebook's choose-one rule
  makes each of them a fit: the three cells count as right for a single supported choice,
  and AO and AP are compared only when both mark AN. Where the focus
  is F and the reference marks no purpose, the five cells are left out.
- Local revision: distinguish two advice requests and omit three ambiguous comparisons.
  Recognize constant boolean formulas without calculation; other formulas need cached values.
- Charge one additional error per missing parent, skip violation, multiple-purpose block or
  orphan subtype block, unless the skip or purpose error already costs agreement. On skipped
  rows charge only for the skip, not for further inconsistencies in the skipped sections.
- Reward: agreement on the scored cells, rescaled so that the workbook made without reading any
  post (F=1 on every row and nothing else, which passes every gate) earns 0:
  reward = clamp((adjusted_accuracy - baseline) / (1 - baseline), 0, 1), with no extra
  denominator or credit for redundant flags. Baseline is computed here from the reference.

A deliverable that cannot be read as asked (missing, a link, larger than 20 MiB or 256 MiB
unpacked, not an .xlsx, a non-boolean cell, ...) scores 0 with the reason; it never raises.
"""

from __future__ import annotations

import csv
import io
import os
import re
import stat
import zipfile
from contextlib import closing
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter

FIRST_ROW, LAST_ROW = 2, 96
HEADER_COLUMNS = 44                       # A..AR
CODE_COLUMNS = [get_column_letter(c) for c in range(6, 45)]   # F..AR
FOCUS = ("F", "G", "H")
PURPOSES = ("AN", "AQ", "AR")             # AO and AP are subcodes of AN
PURPOSE_BLOCK = ("AN", "AO", "AP", "AQ", "AR")
PARENTS = {"I": "J K L M N O P Q R S T".split(), "U": "V W X Y Z".split(),
           "AA": "AB AC AD AE AF AG AH".split(), "AI": "AJ AK AL".split()}
UNSCORED_ROWS = {25: "left nearly uncoded in the reference", 30: "no body text",
                 82: "left uncoded in the reference", 95: "no body text"}
UNSCORED_COLUMNS = {"I": "parent of J-T", "U": "parent of V-Z", "AA": "parent of AB-AH",
                    "AI": "parent of AJ-AL", "AM": "section title of AN-AR"}
COPIED_ROWS = {76: 67}                    # row 76's post is row 67's, verbatim
SCORED_COLUMNS = [c for c in CODE_COLUMNS if c not in UNSCORED_COLUMNS]
SCORED_ROWS = [r for r in range(FIRST_ROW, LAST_ROW + 1) if r not in UNSCORED_ROWS]

MAX_BYTES = 20 * 2**20
MAX_UNPACKED = 256 * 2**20
MAX_MEMBERS = 10_000
TRUE = {"1", "true", "t", "yes", "y"}
FALSE = {"", "0", "false", "f", "no", "n"}
CONSTANT = re.compile(r"=\s*(?:(true|false)\s*(?:\(\s*\))?|([01]))\s*", re.IGNORECASE)


class Unreadable(Exception):
    """The deliverable cannot be read as an .xlsx workbook."""


class NotBoolean(Exception):
    """A code cell holds something other than a boolean."""


def _show(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def to_bool(value: object) -> int:
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        if value == 1:
            return 1
        if value == 0:
            return 0
    if isinstance(value, str):
        text = value.strip().lower()
        if text in FALSE:
            return 0
        if text in TRUE:
            return 1
    raise NotBoolean(_show(value))


def read_grid(data: bytes) -> list[tuple]:
    """First-sheet values, resolving literal boolean formulas in the annotation area."""
    if len(data) > MAX_BYTES:
        raise Unreadable(f"the file is larger than {MAX_BYTES} bytes (20 MiB)")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            unpacked = sum(member.file_size for member in members)
    except Exception as error:  # BadZipFile, or a damaged directory raising something else
        raise Unreadable(f"not an .xlsx (zip) file: {type(error).__name__}: {error}") from None
    if len(members) > MAX_MEMBERS or unpacked > MAX_UNPACKED:
        raise Unreadable(f"{len(members)} parts, {unpacked} bytes unpacked: too large")
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
    except Exception as error:  # openpyxl raises many types for a malformed workbook
        raise Unreadable(f"openpyxl cannot open it: {type(error).__name__}: {error}") from None
    try:
        if not workbook.sheetnames:
            raise Unreadable("no sheets")
        sheet = workbook[workbook.sheetnames[0]]
        if not hasattr(sheet, "iter_rows"):
            raise Unreadable(f"the first sheet, {sheet.title!r}, is not a worksheet")
        grid = list(sheet.iter_rows(min_row=1, max_row=LAST_ROW, min_col=1,
                                    max_col=HEADER_COLUMNS, values_only=True))
        with closing(load_workbook(io.BytesIO(data), read_only=True, data_only=False,
                                   keep_links=False)) as source:
            rows = source[sheet.title].iter_rows(min_row=FIRST_ROW, max_row=LAST_ROW,
                                                 min_col=6, max_col=HEADER_COLUMNS)
            for index, cells in enumerate(rows, FIRST_ROW - 1):
                values = list(grid[index])
                for column, cell in enumerate(cells, 5):
                    if cell.data_type != "f":
                        continue
                    match = CONSTANT.fullmatch(cell.value) if isinstance(cell.value, str) else None
                    if match:
                        values[column] = to_bool(match[1] or match[2])
                    elif values[column] is None or values[column] == "":
                        raise Unreadable(f"{cell.coordinate}: formula has no stored boolean result")
                grid[index] = tuple(values)
    except Unreadable:
        raise
    except Exception as error:
        raise Unreadable(f"the first sheet cannot be read: {type(error).__name__}: {error}") \
            from None
    finally:
        workbook.close()
    while len(grid) < LAST_ROW:
        grid.append((None,) * HEADER_COLUMNS)
    return [tuple(row) + (None,) * (HEADER_COLUMNS - len(row)) for row in grid]


def _header(value: object) -> object:
    return " ".join(value.split()) if isinstance(value, str) else value


def _cell(grid: list[tuple], row: int, column: str) -> object:
    return grid[row - 1][column_index_from_string(column) - 1]


def apply_local_review(staged: list[tuple], codes: dict, unscored: set) -> None:
    """Overlay adjudicated advice and mask ambiguous readings, never entire posts."""
    edits = (
        (29, "AIA028", "AO", 0, 1),
        (29, "AIA028", "AP", 1, 0),
        (69, "AIA068", "AP", 0, 1),
        (49, "AIA048", "O", 1, None),
        (49, "AIA048", "AE", 1, None),
        (94, "AIA093", "J", 1, None),
    )
    for row, post_id, column, previous, revised in edits:
        if (_cell(staged, row, "A") != post_id or not codes[row]["F"]
                or codes[row][column] != previous or (row, column) in unscored
                or (column in ("AO", "AP") and not codes[row]["AN"])):
            raise ValueError(f"{column}{row}: local review no longer matches the imported reference")
        if revised is None:
            unscored.add((row, column))
        else:
            codes[row][column] = revised


def load_reference(assets: Path) -> dict:
    """The corrected reference codes, the unscored cells and the staged input's grid."""
    staged = read_grid((assets / "ai_addiction_dataset_n95.xlsx").read_bytes())
    v11 = read_grid((assets / "ai_addiction_human_annotations_n95.xlsx").read_bytes())
    for row in range(FIRST_ROW, LAST_ROW + 1):
        for column in range(5):
            if staged[row - 1][column] != v11[row - 1][column]:
                cell = f"{get_column_letter(column + 1)}{row}"
                raise ValueError(f"reference and input differ in {cell}")
    codes = {r: {c: to_bool(_cell(v11, r, c)) for c in CODE_COLUMNS}
             for r in range(FIRST_ROW, LAST_ROW + 1)}
    unscored: set[tuple[int, str]] = set()
    with open(assets / "reference_corrections.tsv", encoding="utf-8", newline="") as handle:
        for line in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
            row, column, verdict = int(line["row"]), line["column"], line["verdict"]
            where = f"reference_corrections.tsv {column}{row}"
            if line["post_id"] != _cell(staged, row, "A") or column not in CODE_COLUMNS:
                raise ValueError(f"{where}: post {line['post_id']} is not row {row}'s")
            if row in UNSCORED_ROWS or row in COPIED_ROWS or column in UNSCORED_COLUMNS:
                raise ValueError(f"{where}: the cell is not scored anyway")
            if int(line["v11"]) != codes[row][column]:
                raise ValueError(f"{where}: v1.1's value is {codes[row][column]}, "
                                 f"not {line['v11']}")
            if verdict == "changed":
                if int(line["value"]) != 1 - codes[row][column]:
                    raise ValueError(f"{where}: a change must flip the value")
                codes[row][column] = int(line["value"])
            elif verdict == "unscored":
                unscored.add((row, column))
            elif verdict != "kept":
                raise ValueError(f"{where}: unknown verdict {verdict!r}")
    apply_local_review(staged, codes, unscored)
    for copy, source in COPIED_ROWS.items():
        codes[copy] = dict(codes[source])
        unscored |= {(copy, column) for row, column in set(unscored) if row == source}
    for row in SCORED_ROWS:
        multi = sum(codes[row][c] for c in PURPOSES) > 1
        left_out = sum((row, c) in unscored for c in PURPOSE_BLOCK)
        if multi and left_out not in (0, len(PURPOSE_BLOCK)):
            raise ValueError(f"row {row}: a multi-purpose row's purpose cells go out together")
        if sum(codes[row][c] for c in FOCUS) != 1:
            raise ValueError(f"row {row}: the reference has no single focus label")
    return {"codes": codes, "unscored": unscored, "staged": staged}


def agreement(candidate: dict, reference: dict) -> tuple[dict, int]:
    """Mismatched columns per row and number of comparisons."""
    codes, unscored = reference["codes"], reference["unscored"]
    wrong = {row: set() for row in candidate}
    scored = 0
    for row in SCORED_ROWS:
        ref, cand = codes[row], candidate[row]
        ref_purposes = {c for c in PURPOSES if ref[c]}
        cand_purposes = {c for c in PURPOSES if cand[c]}
        for column in SCORED_COLUMNS:
            if (row, column) in unscored:
                continue
            ok = cand[column] == ref[column]
            if column in PURPOSE_BLOCK:
                if ref["F"] and not ref_purposes:
                    continue
                if len(ref_purposes) > 1:
                    if column in PURPOSES:
                        ok = len(cand_purposes) == 1 and cand_purposes <= ref_purposes
                    elif "AN" not in cand_purposes or "AN" not in ref_purposes:
                        continue
            scored += 1
            if not ok:
                wrong[row].add(column)
    return wrong, scored


def consistency(candidate: dict, wrong: dict) -> dict:
    """Count structural violations; avoid charging twice for the same positive code."""
    counts = dict(missing_parents=0, skipped_rows_with_codes=0, multiple_purposes=0,
                  orphan_advice=0, additional_errors=0)
    for row, codes in candidate.items():
        positive = {column for column in CODE_COLUMNS[3:] if column != "AM" and codes[column]}
        if not codes["F"]:
            if positive:
                counts["skipped_rows_with_codes"] += 1
                counts["additional_errors"] += not positive.intersection(wrong[row])
            continue
        for parent, children in PARENTS.items():
            if not codes[parent] and positive.intersection(children):
                counts["missing_parents"] += 1
                counts["additional_errors"] += 1
        purposes = positive.intersection(PURPOSES)
        if len(purposes) > 1:
            counts["multiple_purposes"] += 1
            counts["additional_errors"] += not purposes.intersection(wrong[row])
        advice = positive.intersection(("AO", "AP"))
        if advice and not codes["AN"]:
            counts["orphan_advice"] += 1
            counts["additional_errors"] += not advice.intersection(wrong[row])
    return counts


def score_bytes(data: bytes, reference: dict) -> dict:
    try:
        grid = read_grid(data)
    except Unreadable as error:
        return {"reward": 0.0, "gate": "unreadable_workbook", "error": str(error)}
    staged = reference["staged"]
    for column in range(HEADER_COLUMNS):
        if _header(grid[0][column]) != _header(staged[0][column]):
            return {"reward": 0.0, "gate": "header_mismatch",
                    "cell": f"{get_column_letter(column + 1)}1",
                    "found": _show(grid[0][column]), "expected": _show(staged[0][column])}
    for row in range(FIRST_ROW, LAST_ROW + 1):
        for column in range(5):
            if grid[row - 1][column] != staged[row - 1][column]:
                return {"reward": 0.0, "gate": "metadata_mismatch",
                        "cell": f"{get_column_letter(column + 1)}{row}"}
    candidate: dict[int, dict[str, int]] = {}
    for row in range(FIRST_ROW, LAST_ROW + 1):
        candidate[row] = {}
        for column in CODE_COLUMNS:
            try:
                candidate[row][column] = to_bool(_cell(grid, row, column))
            except NotBoolean as error:
                return {"reward": 0.0, "gate": "not_boolean", "cell": f"{column}{row}",
                        "found": str(error)}
    for row in range(FIRST_ROW, LAST_ROW + 1):
        labels = sum(candidate[row][c] for c in FOCUS)
        if labels != 1:
            return {"reward": 0.0, "gate": "focus_not_exactly_one", "row": row,
                    "focus_labels": labels}
    wrong, scored = agreement(candidate, reference)
    wrong_cells = sum(map(len, wrong.values()))
    structure = consistency(candidate, wrong)
    total_errors = wrong_cells + structure["additional_errors"]
    baseline_codes = {row: {c: int(c == "F") for c in CODE_COLUMNS} for row in candidate}
    base_wrong, base_scored = agreement(baseline_codes, reference)
    baseline_errors = sum(map(len, base_wrong.values()))
    baseline = (base_scored - baseline_errors) / base_scored
    accuracy = (scored - wrong_cells) / scored
    adjusted_accuracy = max(0.0, (scored - total_errors) / scored)
    reward = min(1.0, max(0.0, (adjusted_accuracy - baseline) / (1.0 - baseline)))
    return {"reward": reward, "unrounded_reward": reward, "accuracy": accuracy,
            "baseline_accuracy": baseline, "adjusted_accuracy": adjusted_accuracy,
            "scored_cells": scored, "wrong_cells": wrong_cells, "structure": structure,
            "total_errors": total_errors, "conditional_cells": scored - base_scored,
            "fixed_denominator_diagnostic": max(0.0, 1 - total_errors / baseline_errors)}


def score_path(path: Path, assets: Path) -> dict:
    """Score the deliverable at path: a regular file, never followed through a link."""
    reference = load_reference(assets)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return {"reward": 0.0, "gate": "missing_output"}
    except OSError as error:
        return {"reward": 0.0, "gate": "unreadable_workbook",
                "error": f"cannot open: {error.strerror}"}
    try:  # checked on the descriptor: os.fdopen itself raises on a directory
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return {"reward": 0.0, "gate": "unreadable_workbook", "error": "not a regular file"}
        chunks, size = [], 0
        while size <= MAX_BYTES:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    finally:
        os.close(fd)
    return score_bytes(b"".join(chunks), reference)
