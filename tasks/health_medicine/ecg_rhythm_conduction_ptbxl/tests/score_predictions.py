"""Scoring for ecg_rhythm_conduction_ptbxl: v1.1's scripts/score_predictions.py with a new scale and a tolerant reader.

v1.1 computed the macro F1 (mean of the 13 per-label F1 scores) against the gold standard and gave
1.0 at macro F1 >= 0.70, macro F1 / 0.70 below it. Its parse is kept as a gate (the header, one
row per required ecg_id, every value binary), with these differences:

- Scale: reward = clip((F1 - B) / (F_FULL - B), 0, 1). B = 0.243 is the all-ones macro F1
  (0.24280) rounded to three decimals, so all ones earns 0; the instruction defines B
  but does not print it, as its value follows from the hidden label prevalences. F_FULL = 0.79 is
  the macro F1 of the reference solution (solution: LightGBM on 100 Hz and 500 Hz
  features, refitted on all training patients, and a 1D CNN, averaged with a weight chosen on
  held-out training patients; 4 CPUs, about 34 minutes, 0.7947), rounded down to 0.01; the
  instruction prints it without the method. v1.1 paid 0.326 for all ones on its test set and
  credit linear in F1 from 0.
- Rows are a set keyed by ecg_id, not a sequence: any order passes, a duplicate, missing or
  extra ID fails (v1.1 compared the ID list in order).
- The bytes are decoded as utf-8-sig, so a byte-order mark is accepted; header cells are compared
  after stripping spaces ("ecg_id, SR, ..." as the instruction prints it); a value counts as
  binary when it is a number equal to 0 or 1 ("1", "1.0", " 0 "), an ID that is an integer
  written as a float ("101773.0") is that integer, and trailing empty cells (a trailing comma)
  are ignored, as are blank lines, including ones holding only spaces or commas. v1.1 accepted only
  the literal "0" and "1".
- A file that cannot be decoded or parsed scores 0 with the reason instead of raising.

The gold standard is this rebuild's: the public PTB-XL statements of each test record's source
under the rule the instruction states (a rhythm statement counts when present, a diagnostic one
at likelihood above 50); v1.1's counted AFIB and AFLT only at likelihood 100.
"""

from __future__ import annotations

import csv
import io
import math
import re

LABELS = ["SR", "STACH", "SBRAD", "SARRH", "AFIB", "AFLT", "PACE", "CLBBB", "CRBBB", "LAFB", "1AVB", "IRBBB", "NORM"]
B = 0.243
F_FULL = 0.79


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


def label_metrics(pred: list[int], gold: list[int]) -> tuple[float, dict[str, int]]:
    tp = sum(1 for predicted, actual in zip(pred, gold) if predicted == actual == 1)
    fp = sum(pred) - tp
    fn = sum(gold) - tp
    denom = 2 * tp + fp + fn
    f1 = 0.0 if denom == 0 else 2.0 * tp / denom
    return f1, {"tp": tp, "fp": fp, "fn": fn}


def score(agent_bytes: bytes, gold_text: str, labels: list[str] = LABELS, b: float = B, f_full: float = F_FULL) -> dict:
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
    counts = {}
    for column, label in enumerate(labels):
        per_label[label], counts[label] = label_metrics(
            [agent[key][column] for key in ids], [gold[key][column] for key in ids]
        )
    macro = sum(per_label.values()) / len(labels)
    reward = min(1.0, max(0.0, (macro - b) / (f_full - b)))
    return {"reward": reward, "macro_f1": macro, "per_label_f1": per_label, "baseline_b": b, "f_full": f_full,
            "rows": len(ids), "macro_f1_minus_full": macro - f_full, "per_label_counts": counts}
