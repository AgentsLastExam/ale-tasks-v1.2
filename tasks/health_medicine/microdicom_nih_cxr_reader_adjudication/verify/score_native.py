"""Unchanged TSV and bounding-box helpers from v1.1."""
import csv
import io
from decimal import Decimal, InvalidOperation
from typing import Any

REQUIRED_BOX_HEADERS = [
    "case_id",
    "selected_reader",
    "final_x",
    "final_y",
    "final_width",
    "final_height",
]

REQUIRED_LOG_HEADERS = [
    "case_id",
    "selected_reader",
    "disagreement_type",
    "resolution_basis",
]

REQUIRED_IMPRESSION_HEADERS = [
    "case_id",
    "final_finding_label",
    "final_impression_label",
]

BOX_IOU_THRESHOLD = Decimal("0.50")

def _normalize_text(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()

def _normalize_field(value: str) -> str:
    return _normalize_text(value)

def _parse_decimal(value: str) -> Decimal:
    try:
        return Decimal(_normalize_field(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid decimal field: {value!r}") from exc

def _parse_tsv(text: str, expected_headers: list[str]) -> list[dict[str, str]]:
    normalized = _normalize_text(text)
    if not normalized:
        raise ValueError("empty TSV payload")
    reader = csv.DictReader(io.StringIO(normalized), delimiter="\t")
    headers = reader.fieldnames or []
    if headers != expected_headers:
        raise ValueError(f"header mismatch: expected {expected_headers!r}, got {headers!r}")
    return [{key: _normalize_field(value or "") for key, value in row.items()} for row in reader]

def _sort_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(rows, key=lambda row: row["case_id"])

def _exact_text_table_match(candidate_text: str, reference_text: str, headers: list[str]) -> bool:
    candidate_rows = _sort_rows(_parse_tsv(candidate_text, headers))
    reference_rows = _sort_rows(_parse_tsv(reference_text, headers))
    return candidate_rows == reference_rows

def _case_box_map(text: str) -> dict[str, dict[str, Any]]:
    rows = _parse_tsv(text, REQUIRED_BOX_HEADERS)
    parsed: dict[str, dict[str, Any]] = {}
    for row in rows:
        case_id = row["case_id"]
        if not case_id or case_id in parsed:
            raise ValueError(f"invalid or duplicate case_id in boxes TSV: {case_id!r}")
        parsed[case_id] = {
            "selected_reader": row["selected_reader"],
            "x": _parse_decimal(row["final_x"]),
            "y": _parse_decimal(row["final_y"]),
            "width": _parse_decimal(row["final_width"]),
            "height": _parse_decimal(row["final_height"]),
        }
    return parsed

def _iou(candidate: dict[str, Any], reference: dict[str, Any]) -> Decimal:
    cand_x2 = candidate["x"] + candidate["width"]
    cand_y2 = candidate["y"] + candidate["height"]
    ref_x2 = reference["x"] + reference["width"]
    ref_y2 = reference["y"] + reference["height"]
    inter_x1 = max(candidate["x"], reference["x"])
    inter_y1 = max(candidate["y"], reference["y"])
    inter_x2 = min(cand_x2, ref_x2)
    inter_y2 = min(cand_y2, ref_y2)
    inter_w = max(Decimal("0"), inter_x2 - inter_x1)
    inter_h = max(Decimal("0"), inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    if inter_area <= 0:
        return Decimal("0")
    cand_area = candidate["width"] * candidate["height"]
    ref_area = reference["width"] * reference["height"]
    union = cand_area + ref_area - inter_area
    if union <= 0:
        return Decimal("0")
    return inter_area / union

def _boxes_pass(candidate_text: str, reference_text: str) -> bool:
    candidate_boxes = _case_box_map(candidate_text)
    reference_boxes = _case_box_map(reference_text)
    if set(candidate_boxes) != set(reference_boxes):
        return False
    for case_id, ref in reference_boxes.items():
        cand = candidate_boxes[case_id]
        if cand["selected_reader"] not in {"reader_a", "reader_b"}:
            return False
        if cand["selected_reader"] != ref["selected_reader"]:
            return False
        if cand["width"] <= 0 or cand["height"] <= 0:
            return False
        if _iou(cand, ref) < BOX_IOU_THRESHOLD:
            return False
    return True
