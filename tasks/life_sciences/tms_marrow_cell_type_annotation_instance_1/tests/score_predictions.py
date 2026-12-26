"""Scoring for tms_marrow_cell_type_annotation_instance_1: v1.1's eval.py with the MPP B classes merged
and a tolerant reader.

v1.1 checked the header `cell_id,predicted_cell_type`, one row per reference cell (no duplicate, missing
or extra cell_id), every label in the fixed 21-label list, then computed accuracy and the macro F1 over
the 21 labels (per-label F1 = 2TP / (2TP + FP + FN), 0 when a label is neither true nor predicted) and
passed at macro F1 >= 0.75 and accuracy >= 0.85, scoring 1.0 or 0.0. Kept, with these differences:

- "MPP Fraction B" and "MPP Fraction B + C" are one class. Both the reference and the prediction map
  either label to the merged class before scoring, so either label is correct for a cell of either;
  accuracy counts a cell correct when the merged labels agree, and the macro F1 is the mean over the
  20 merged classes. The split is strongly associated with sort plate and mouse (the audit's F2).
  The thresholds are unchanged. Signed margins and merged class counts describe performance within
  each reward tier; neither these diagnostics nor the unmerged metrics add credit.
- The bytes are decoded as utf-8-sig (a byte-order mark is accepted); records are read with universal
  newlines (CRLF and CR-only line ends); empty records (blank lines, including ones holding only spaces)
  are ignored; every field, header and data alike, is compared after stripping surrounding whitespace
  ("cell_id, label" rows), as no cell_id or label has any. v1.1 raised on a byte-order mark, CR-only line
  ends, a blank record and a header with spaces, and scored data fields with spaces 0.
- Anything else that is not a gradable table scores 0 with the reason (no header, a wrong header such
  as a pandas index column or a third column, a row without exactly two fields, a duplicate, missing or
  extra cell_id, a label outside the list, undecodable bytes, a CSV error), where v1.1 raised and the run
  got no score. Apart from the surrounding whitespace, labels and cell_ids are compared exactly, as in
  v1.1 (another case, another Unicode normalisation or another separator is a label outside the list).
"""

from __future__ import annotations

import csv
import io
from collections import Counter

HEADER = ["cell_id", "predicted_cell_type"]
GROUND_TRUTH_HEADER = ["cell_id", "cell_type"]
LABELS = [
    "BM CD4 T cell",
    "BM CD8 + CD4 T cell",
    "CD4+ macrophage",
    "Klrb1a/b/c(-) NK cell",
    "MPP Fraction A + HSC",
    "MPP Fraction B",
    "MPP Fraction B + C",
    "NK cell",
    "Unknown Progenitor",
    "basophil",
    "common lymphoid progenitor cell",
    "early pro B cell",
    "granulocyte",
    "granulocyte monocyte progenitor cell",
    "granulocytopoietic cell",
    "immature B cell",
    "late pro B cell",
    "megakaryocyte-erythroid progenitor cell",
    "monocyte + promonocyte",
    "naïve B cell",
    "pre B cell",
]
MERGED = "MPP Fraction B / MPP Fraction B + C"
MERGE = {"MPP Fraction B": MERGED, "MPP Fraction B + C": MERGED}
CLASSES = [label for label in LABELS if label not in MERGE] + [MERGED]
PASS_MACRO_F1 = 0.75
PASS_ACCURACY = 0.85


class Rejected(ValueError):
    """The delivered file is not a gradable prediction table."""


def parse_table(text: str, header: list[str]) -> dict[str, str]:
    """cell_id -> label for a two-column table with this header; raises Rejected otherwise."""
    try:
        rows = [r for r in csv.reader(io.StringIO(text, newline="")) if any(c.strip() for c in r)]
    except csv.Error as exc:
        raise Rejected(f"CSV error: {exc}") from None
    if not rows:
        raise Rejected("no header row")
    found = [c.strip() for c in rows[0]]
    if found != header:
        raise Rejected(f"header {[c[:40] for c in found[:5]]} is not {header}")
    table: dict[str, str] = {}
    for n, row in enumerate(rows[1:], start=2):
        if len(row) != 2:
            raise Rejected(f"record {n} has {len(row)} fields, expected 2")
        cell_id, label = (field.strip() for field in row)
        if cell_id in table:
            raise Rejected(f"duplicate cell_id {cell_id[:60]!r} (record {n})")
        table[cell_id] = label
    if not table:
        raise Rejected("no data rows")
    return table


def class_metrics(
    truth: list[str], pred: list[str], classes: list[str]
) -> tuple[dict[str, float], dict[str, dict[str, int]]]:
    support = Counter(truth)
    predicted = Counter(pred)
    matched = Counter(actual for actual, called in zip(truth, pred) if actual == called)
    f1 = {}
    counts = {}
    for label in classes:
        tp = matched[label]
        fp = predicted[label] - tp
        fn = support[label] - tp
        counts[label] = {"tp": tp, "fp": fp, "fn": fn}
        denom = 2 * tp + fp + fn
        f1[label] = 0.0 if denom == 0 else 2.0 * tp / denom
    return f1, counts


def reference_table(reference_text: str) -> dict[str, str]:
    """The verifier's own reference; any problem raises (a verifier error, never a 0)."""
    table = parse_table(reference_text, GROUND_TRUTH_HEADER)
    bad = sorted({label for label in table.values() if label not in LABELS})
    if bad:
        raise RuntimeError(f"reference holds labels outside the list: {bad[:3]}")
    return table


def score(agent_bytes: bytes, reference_text: str) -> dict:
    """{"reward", "accuracy", "macro_f1", ...}, or {"reward": 0, "error"} for an ungradable file."""
    reference = reference_table(reference_text)
    try:
        text = agent_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return {"reward": 0.0, "error": f"not UTF-8 text: {exc}"}
    try:
        agent = parse_table(text, HEADER)
    except Rejected as exc:
        return {"reward": 0.0, "error": str(exc)}
    missing = sorted(set(reference) - set(agent))
    extra = sorted(set(agent) - set(reference))
    if missing or extra:
        return {"reward": 0.0, "error": f"cell_id set differs: {len(missing)} missing (e.g. {missing[:2]}), "
                                        f"{len(extra)} extra (e.g. {[e[:60] for e in extra[:2]]})"}
    unsupported = sorted({label for label in agent.values() if label not in LABELS})
    if unsupported:
        return {"reward": 0.0, "error": f"labels outside allowed_labels.txt: {[u[:60] for u in unsupported[:3]]}"}
    ids = list(reference)
    truth = [reference[i] for i in ids]
    pred = [agent[i] for i in ids]
    truth_m = [MERGE.get(t, t) for t in truth]
    pred_m = [MERGE.get(p, p) for p in pred]
    per_class, counts = class_metrics(truth_m, pred_m, CLASSES)
    correct = sum(entry["tp"] for entry in counts.values())
    accuracy = correct / len(ids)
    macro_f1 = sum(per_class.values()) / len(CLASSES)
    passes = macro_f1 >= PASS_MACRO_F1 and accuracy >= PASS_ACCURACY
    v11_per_label, _ = class_metrics(truth, pred, LABELS)
    return {
        "reward": 1.0 if passes else 0.0,
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "per_class_f1": per_class,
        "per_class_counts": counts,
        "correct": correct,
        "accuracy_margin": accuracy - PASS_ACCURACY,
        "macro_f1_margin": macro_f1 - PASS_MACRO_F1,
        "v11_accuracy": sum(t == p for t, p in zip(truth, pred)) / len(ids),
        "v11_macro_f1": sum(v11_per_label.values()) / len(LABELS),
        "rows": len(ids),
        "pass_macro_f1": PASS_MACRO_F1,
        "pass_accuracy": PASS_ACCURACY,
    }
