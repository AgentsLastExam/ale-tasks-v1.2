"""Score output/sa_aki_patients.csv: reward 1 when its subject_id set equals the reference set.

v1.1's rule (scripts/score_outputs.py), unchanged: the header row must be exactly `subject_id`
(cells stripped), every further non-blank row must be one integer subject_id, and the set of
IDs must equal the reference set exactly; row order, duplicates, blank lines, CRLF and quoting
do not matter. Anything else scores 0 with the reason.

Decoding (v1.1 read UTF-8 only, so a byte-order mark failed the header): bytes starting FF FE
are UTF-16 (what PowerShell 5.1's `>` writes); everything else is UTF-8 with or without a
byte-order mark. Only a regular file is read, and it is never followed as a link; a missing,
non-regular, oversized or undecodable output scores 0.

The reference is this verifier's own copy (assets/gold_labels.csv), for the in-stay
suspected-infection clock in the instruction. Counts and F1 are diagnostics only.
An unreadable reference is a verifier error, never a 0.
"""

import csv
import io
import os
import stat
from pathlib import Path

from orbit_verify import write

OUTPUT = Path("/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/output/sa_aki_patients.csv")
REFERENCE = Path("assets/gold_labels.csv")
MAX_BYTES = 1 << 20
HEADER = ["subject_id"]


def subject_ids(text: str, strict: bool) -> tuple[set[int], str | None]:
    """v1.1's _read_subject_id_set: (ids, None) or (empty, reason)."""
    try:
        rows = [row for row in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in row)]
    except csv.Error as exc:
        return set(), f"csv_error: {exc}"
    if not rows:
        return set(), "empty_csv"
    header = [cell.strip() for cell in rows[0]]
    if (strict and header != HEADER) or (not strict and (not header or header[0] != "subject_id")):
        return set(), "invalid_header"
    ids = set()
    for row in rows[1:]:
        if strict and len(row) != 1:
            return set(), "unexpected_extra_columns"
        value = row[0].strip()
        if not value:
            continue
        try:
            ids.add(int(value))
        except ValueError:
            return set(), "subject_id_not_integer"
    return ids, None


def delivered_text() -> tuple[str | None, str | None]:
    try:
        st = os.lstat(OUTPUT)
    except FileNotFoundError:
        return None, "missing_output"
    if not stat.S_ISREG(st.st_mode):
        return None, "not_a_regular_file"
    if st.st_size > MAX_BYTES:
        return None, f"output larger than {MAX_BYTES} bytes"
    fd = os.open(OUTPUT, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    try:
        return (data.decode("utf-16") if data.startswith(b"\xff\xfe") else data.decode("utf-8-sig")), None
    except UnicodeDecodeError as exc:
        return None, f"undecodable: {exc.reason}"


def verify() -> dict:
    reference, problem = subject_ids(REFERENCE.read_text(encoding="utf-8"), strict=False)
    if problem or not reference:
        raise RuntimeError(f"unusable reference {REFERENCE}: {problem}")

    text, reason = delivered_text()
    if reason is None:
        predicted, reason = subject_ids(text, strict=True)
    if reason is not None:
        return {"reward": 0.0, "reason": reason, "reference_count": len(reference)}
    matches = len(predicted & reference)
    return {
        "reward": 1.0 if predicted == reference else 0.0,
        "reason": "exact_match" if predicted == reference else "set_mismatch",
        "predicted_count": len(predicted),
        "reference_count": len(reference),
        "true_positives": matches,
        "false_positive_count": len(predicted) - matches,
        "false_negative_count": len(reference) - matches,
        "f1": 2 * matches / (len(predicted) + len(reference)),
        "false_positives": sorted(predicted - reference)[:50],
        "false_negatives": sorted(reference - predicted),
    }


if __name__ == "__main__":
    write(verify())
