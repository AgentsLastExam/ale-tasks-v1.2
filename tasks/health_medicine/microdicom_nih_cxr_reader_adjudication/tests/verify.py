"""Score the three adjudication TSVs on the regenerated cohort.

Each file is worth 1/3 and passes or fails as a whole, as in v1.1:

- adjudicated_boxes.tsv passes when its case_ids are exactly the cohort's, each once, and every
  case's selected_reader equals the reference's and its final box has a positive size and an
  intersection over union (IoU) of at least 0.50 with the reference box. The reference box is the
  NIH expert box for that image. The correct reader's draft overlaps it with IoU 0.6-0.9 and the
  other reader's draft with IoU below 0.2, so copying the right reader's box passes, as does a
  redrawn box on the same lesion. Joint reader/box accuracy is diagnostic only.
- adjudication_log.tsv passes when every selected_reader is reader_a or reader_b, every
  disagreement_type is box_disagreement, and its (case_id, selected_reader, disagreement_type)
  rows equal the reference's. Each resolution_basis must be populated with text,
  not a placeholder or a repeated decision field. Its wording is not compared.
- final_impressions.tsv passes when every row has final_finding_label Atelectasis and
  final_impression_label positive_for_atelectasis and its rows equal the reference's. It counts
  only when adjudicated_boxes.tsv passes: both labels are constants the instruction gives, so on
  its own the file earned a third without any adjudication.

Columns are found by name, so every required column must be
present but their order and further columns are free (v1.1 required the exact header line); and
files are decoded as UTF-8 with or without the byte-order mark Windows PowerShell 5.1 writes
(v1.1 rejected the mark, which zeroed all three files).

Verification is separate, so the agent can change nothing in assets/. A missing reference is a
Task error; a missing, unreadable or malformed output fails that file.
"""

import csv
import io
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
OUTPUT_DIR = Path(r"E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output")
REFERENCE_DIR = HERE / "assets" / "reference"
BOXES = "adjudicated_boxes.tsv"
LOG = "adjudication_log.tsv"
IMPRESSIONS = "final_impressions.tsv"

BOX_COLUMNS = ["case_id", "selected_reader", "final_x", "final_y", "final_width", "final_height"]
LOG_COLUMNS = ["case_id", "selected_reader", "disagreement_type", "resolution_basis"]
LOG_COMPARED = ["case_id", "selected_reader", "disagreement_type"]
IMPRESSION_COLUMNS = ["case_id", "final_finding_label", "final_impression_label"]
READERS = {"reader_a", "reader_b"}
BOX_IOU_THRESHOLD = Decimal("0.50")
BASIS_PLACEHOLDERS = {
    "na", "nan", "none", "null", "nil", "unknown", "missing", "blank", "tbd", "todo",
    "placeholder", "pending", "yes", "no", "ok", "done", "x", "test", "dummy", "tba",
    "notapplicable", "notavailable", "notprovided", "notrecorded", "nobasis", "norationale",
    "readera", "readerb", "boxdisagreement", "resolutionbasis", "positiveforatelectasis",
    "sameasabove", "seeabove", "ditto",
}
BASIS_BOILERPLATE = BASIS_PLACEHOLDERS | {
    "a", "b", "n", "i", "the", "is", "was", "for", "of", "and", "because", "not",
    "case", "id", "reader", "box", "disagreement", "resolution", "basis", "reason", "rationale",
    "given", "available", "applicable", "provided", "recorded", "documented", "specified",
    "selected", "select", "chosen", "chose", "choice", "preferred", "correct", "better",
    "final", "finding", "impression", "label", "positive", "atelectasis",
}


class Invalid(ValueError):
    """The file does not meet its contract."""


def _parse_tsv(text: str, required: list[str]) -> list[dict[str, str]]:
    """Rows of a tab-delimited table, each holding the required columns, stripped."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise Invalid("empty file")
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    try:
        header = [name.strip() for name in reader.fieldnames or []]
        missing = [name for name in required if name not in header]
        if missing:
            raise Invalid(f"missing columns {missing}; header {header[:20]}")
        reader.fieldnames = header
        rows = []
        for row in reader:
            if None in row:
                raise Invalid(f"line {reader.line_num} has more fields than the header")
            rows.append({name: (row[name] or "").strip() for name in required})
    except csv.Error as exc:
        raise Invalid(f"not a readable TSV: {exc}") from None
    return rows


def _read(path: Path, required: list[str]) -> list[dict[str, str]]:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        raise Invalid("missing") from None
    except OSError as exc:
        raise Invalid(f"unreadable: {exc}") from None
    except UnicodeDecodeError as exc:
        raise Invalid(f"not UTF-8: {exc}") from None
    return _parse_tsv(text, required)


def _decimal(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except (InvalidOperation, ValueError):
        raise Invalid(f"not a number: {value!r}") from None
    if not number.is_finite():
        raise Invalid(f"not a finite number: {value!r}")
    return number


def _box_map(rows: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    boxes: dict[str, dict[str, Any]] = {}
    for row in rows:
        case_id = row["case_id"]
        if not case_id or case_id in boxes:
            raise Invalid(f"empty or duplicate case_id {case_id!r}")
        boxes[case_id] = {
            "selected_reader": row["selected_reader"],
            "x": _decimal(row["final_x"]),
            "y": _decimal(row["final_y"]),
            "width": _decimal(row["final_width"]),
            "height": _decimal(row["final_height"]),
        }
    return boxes


def _iou(a: dict[str, Any], b: dict[str, Any]) -> Decimal:
    inter_w = min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"])
    inter_h = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
    if inter_w <= 0 or inter_h <= 0:
        return Decimal(0)
    inter = inter_w * inter_h
    union = a["width"] * a["height"] + b["width"] * b["height"] - inter
    return inter / union if union > 0 else Decimal(0)


def _check_boxes(reference: dict[str, dict[str, Any]]) -> dict[str, Any]:
    candidate = _box_map(_read(OUTPUT_DIR / BOXES, BOX_COLUMNS))
    if set(candidate) != set(reference):
        raise Invalid(
            f"case_ids differ: missing {sorted(set(reference) - set(candidate))}, "
            f"extra {sorted(set(candidate) - set(reference))}"
        )
    cases = {}
    for case_id in sorted(reference):
        cand, ref = candidate[case_id], reference[case_id]
        positive = cand["width"] > 0 and cand["height"] > 0
        iou = _iou(cand, ref) if positive else Decimal(0)
        cases[case_id] = {
            "selected_reader": cand["selected_reader"],
            "reader_ok": cand["selected_reader"] == ref["selected_reader"],
            "iou": round(float(iou), 4),
            "box_ok": positive and iou >= BOX_IOU_THRESHOLD,
        }
    failed = [c for c, r in cases.items() if not (r["reader_ok"] and r["box_ok"])]
    return {"passed": not failed, "failed_cases": failed, "cases": cases}


def _has_basis(row: dict[str, str]) -> bool:
    words = re.findall(r"[^\W_]+", row["resolution_basis"].casefold())
    if "".join(words) in BASIS_PLACEHOLDERS:
        return False
    case_words = re.findall(r"[^\W_]+", row["case_id"].casefold())
    remaining = set(words) - BASIS_BOILERPLATE - set(case_words) - {"".join(case_words)}
    return any(char.isalpha() for word in remaining for char in word)


def _check_log(reference: list[dict[str, str]]) -> dict[str, Any]:
    rows = _read(OUTPUT_DIR / LOG, LOG_COLUMNS)
    for row in rows:
        if row["selected_reader"] not in READERS:
            raise Invalid(f"selected_reader {row['selected_reader']!r} for {row['case_id']!r}")
        if row["disagreement_type"] != "box_disagreement":
            raise Invalid(f"disagreement_type {row['disagreement_type']!r} for {row['case_id']!r}")
    key = lambda row: tuple(row[name] for name in LOG_COMPARED)  # noqa: E731
    got, want = sorted(map(key, rows)), sorted(map(key, reference))
    differing = sorted({row[0] for row in set(got) ^ set(want)})
    invalid_basis = sorted({row["case_id"] for row in rows if not _has_basis(row)})
    return {
        "passed": got == want and not invalid_basis,
        "rows": len(rows),
        "differing_cases": differing,
        "invalid_basis_cases": invalid_basis,
    }


def _check_impressions(reference: list[dict[str, str]]) -> dict[str, Any]:
    rows = _read(OUTPUT_DIR / IMPRESSIONS, IMPRESSION_COLUMNS)
    for row in rows:
        if row["final_finding_label"] != "Atelectasis":
            raise Invalid(f"final_finding_label {row['final_finding_label']!r} for {row['case_id']!r}")
        if row["final_impression_label"] != "positive_for_atelectasis":
            raise Invalid(
                f"final_impression_label {row['final_impression_label']!r} for {row['case_id']!r}"
            )
    key = lambda row: tuple(row[name] for name in IMPRESSION_COLUMNS)  # noqa: E731
    return {"passed": sorted(map(key, rows)) == sorted(map(key, reference)), "rows": len(rows)}


def _run(check, reference) -> dict[str, Any]:
    try:
        return check(reference)
    except Invalid as exc:
        return {"passed": False, "error": str(exc)}


def verify() -> dict[str, Any]:
    # The verifier's own files first: without them nothing can be scored.
    reference_boxes = _box_map(_parse_tsv((REFERENCE_DIR / BOXES).read_text("utf-8"), BOX_COLUMNS))
    reference_log = _parse_tsv((REFERENCE_DIR / LOG).read_text("utf-8"), LOG_COLUMNS)
    reference_impressions = _parse_tsv(
        (REFERENCE_DIR / IMPRESSIONS).read_text("utf-8"), IMPRESSION_COLUMNS
    )

    boxes = _run(_check_boxes, reference_boxes)
    log = _run(_check_log, reference_log)
    impressions = _run(_check_impressions, reference_impressions)
    impressions["counted"] = impressions["passed"] and boxes["passed"]
    passed = [boxes["passed"], log["passed"], impressions["counted"]]
    total = len(reference_boxes)
    matched = total - len(boxes["failed_cases"]) if "failed_cases" in boxes else None
    return {
        "reward": sum(passed) / 3,
        "files_passed": sum(passed),
        "reader_box_diagnostic": {
            "matched": matched,
            "total": total,
            "accuracy": matched / total if matched is not None else None,
        },
        BOXES: boxes,
        LOG: log,
        IMPRESSIONS: impressions,
    }


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
