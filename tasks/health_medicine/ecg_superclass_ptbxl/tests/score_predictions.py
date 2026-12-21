"""Scoring for ecg_superclass_ptbxl: v1.1's scripts/score_predictions.py with a new scale and a tolerant reader.

v1.1 computed the macro F1 (mean of the per-label F1 scores) against the gold standard and gave
1.0 at macro F1 >= 0.65, macro F1 / 0.65 below it. Its parse is kept as a gate (the header, one
row per required ecg_id, every value binary), with these differences:

- Scale: reward = clip((F1 - B) / (F_FULL - B), 0, 1). Compute B from the same gold as the
  predictions: for each label, all-positive F1 is 2 * positives / (records + positives).
  Keep the unclipped gain for comparison when Orbit rewards tie. F_FULL = 0.77 is
  the macro F1 of the reference solution (solution: a LightGBM + 1D CNN ensemble
  trained on the staged corpus, PTB-XL folds 1-8, with 4 CPUs in about 28 minutes, 0.7705),
  rounded down to 0.01; the instruction prints it without the method. v1.1 paid 0.671 for all
  ones and full credit from 0.65, which a 90-second model on the staged corpus reaches (case
  quick-baseline).
- Rows are a set keyed by ecg_id, not a sequence: any order passes, a duplicate, missing or
  extra ID fails (v1.1 compared the ID list in order).
- The bytes are decoded as utf-8-sig, so a byte-order mark is accepted; header cells are compared
  after stripping spaces ("ecg_id, NORM, ..." as the instruction prints it); a value counts as
  binary when it is a number equal to 0 or 1 ("1", "1.0", " 0 "), an ID that is an integer
  written as a float ("100752.0") is that integer, and trailing empty cells (a trailing comma)
  are ignored, as are blank lines, including ones holding only spaces or commas. v1.1 accepted only
  the literal "0" and "1".
- A file that cannot be decoded or parsed scores 0 with the reason instead of raising.
"""

from __future__ import annotations

import csv
import io
import math
import re

LABELS = ["NORM", "MI", "STTC", "CD", "HYP"]
F_FULL = 0.77


class Rejected(ValueError):
    """The delivered file is not a gradable prediction table."""


def _id(cell: str) -> str:
    s = cell.strip()
    if re.fullmatch(r"\d+", s):
        return str(int(s))
    try:
        v = float(s)
    except ValueError:
        return s
    return str(int(v)) if math.isfinite(v) and v.is_integer() and v >= 0 else s


def _binary(cell: str, where: str) -> int:
    try:
        v = float(cell.strip())
    except ValueError:
        raise Rejected(f"non-binary value {cell[:40]!r} at {where}") from None
    if v == 0:
        return 0
    if v == 1:
        return 1
    raise Rejected(f"non-binary value {cell[:40]!r} at {where}")


def parse_table(text: str, labels: list[str]) -> dict[str, tuple[int, ...]]:
    """ecg_id -> label vector; raises Rejected for anything that is not one clean table."""
    try:
        rows = [r for r in csv.reader(io.StringIO(text, newline="")) if any(c.strip() for c in r)]  # blank lines
    except csv.Error as exc:
        raise Rejected(f"CSV error: {exc}") from None
    if not rows:
        raise Rejected("no header row")
    header = [c.strip() for c in rows[0]]
    expected = ["ecg_id", *labels]
    while len(header) > len(expected) and header[-1] == "":
        header.pop()  # trailing empty cells, as a trailing comma leaves them
    if header != expected:
        raise Rejected(f"header {header[:20]} is not {expected}")
    table: dict[str, tuple[int, ...]] = {}
    for n, row in enumerate(rows[1:], start=2):
        if len(row) > len(expected) and not any(c.strip() for c in row[len(expected):]):
            row = row[: len(expected)]  # trailing empty cells, as a trailing comma leaves them
        if len(row) != len(expected):
            raise Rejected(f"row {n} has {len(row)} fields, expected {len(expected)}")
        key = _id(row[0])
        if key in table:
            raise Rejected(f"duplicate ecg_id {key[:40]!r} (row {n})")
        table[key] = tuple(_binary(c, f"row {n}, {labels[i]}") for i, c in enumerate(row[1:]))
    if not table:
        raise Rejected("no data rows")
    return table


def f1(pred: list[int], gold: list[int]) -> float:
    tp = sum(1 for p, g in zip(pred, gold) if p == 1 and g == 1)
    fp = sum(1 for p, g in zip(pred, gold) if p == 1 and g == 0)
    fn = sum(1 for p, g in zip(pred, gold) if p == 0 and g == 1)
    denom = 2 * tp + fp + fn
    return 0.0 if denom == 0 else 2.0 * tp / denom


def score(agent_bytes: bytes, gold_text: str, labels: list[str] = LABELS, f_full: float = F_FULL) -> dict:
    """{"reward", "macro_f1", "per_label_f1", ...}, or {"reward": 0, "error"} for an ungradable file."""
    gold = parse_table(gold_text, labels)  # the verifier's own copy: a problem here raises
    try:
        text = agent_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return {"reward": 0.0, "error": f"not UTF-8 text: {exc}"}
    try:
        agent = parse_table(text, labels)
    except Rejected as exc:
        return {"reward": 0.0, "error": str(exc)}
    missing = sorted(set(gold) - set(agent))
    extra = sorted(set(agent) - set(gold))
    if missing or extra:
        return {"reward": 0.0, "error": f"ecg_id set differs: {len(missing)} missing (e.g. {missing[:3]}), "
                                        f"{len(extra)} not in record_ids.csv (e.g. {[e[:40] for e in extra[:3]]})"}
    ids = sorted(gold)
    per_label = {}
    predicted_positives = {}
    baseline_scores = []
    for index, label in enumerate(labels):
        predictions = [agent[key][index] for key in ids]
        targets = [gold[key][index] for key in ids]
        per_label[label] = f1(predictions, targets)
        predicted_positives[label] = sum(predictions)
        positives = sum(targets)
        baseline_scores.append(2 * positives / (len(ids) + positives))
    baseline = sum(baseline_scores) / len(labels)
    if baseline >= f_full:
        raise ValueError("gold all-positive baseline must be below the full-credit target")
    macro = sum(per_label.values()) / len(labels)
    gain = (macro - baseline) / (f_full - baseline)
    return {"reward": min(1.0, max(0.0, gain)), "macro_f1": macro, "per_label_f1": per_label,
            "predicted_positives": predicted_positives, "unclipped_gain": gain,
            "baseline_b": baseline, "f_full": f_full, "rows": len(ids)}
