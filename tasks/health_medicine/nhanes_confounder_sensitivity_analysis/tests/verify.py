"""Score the two deliverables with score_outputs.py against this verifier's own reference copy.

A separate verifier receives only the two declared files. Each must be a regular file reached
without a link: it is checked with lstat and opened with O_NOFOLLOW | O_NONBLOCK, so a symbolic
link (to the reference or anywhere else), a FIFO, a directory or any other non-regular file
scores 0 with the reason; v1.1 read the deliverables by following links, in the VM where it had
just decrypted the reference. Files are read as UTF-8 with or without a byte-order mark, else as
Latin-1, so no byte sequence raises. Anything the scorer cannot parse scores 0 (score_outputs);
a broken reference raises, which is a verifier error.
"""

import os
import stat
from pathlib import Path

from orbit_verify import write
from score_outputs import score_output_bundle

OUTPUT = Path("/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/output")
DELIVERABLES = ("hpyl_nsaid_subset.csv", "sensitivity_summary.csv")
REFERENCE = Path("assets")


def read_regular(path: Path) -> tuple[str | None, str | None]:
    """(text, None) for a regular file reached without links, else (None, why)."""
    if os.path.realpath(path.parent) != str(path.parent):
        return None, f"{path.parent} is reached through a link"
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, f"missing output: {path}"
    if not stat.S_ISREG(info.st_mode):
        return None, f"not a regular file: {path} (mode {stat.filemode(info.st_mode)})"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None, f"not a regular file: {path}"
        data = handle.read()
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return data.decode("latin-1"), None


reference_subset = (REFERENCE / "hpyl_nsaid_subset.csv").read_text(encoding="utf-8")
reference_summary = (REFERENCE / "sensitivity_summary.csv").read_text(encoding="utf-8")

texts = {}
problems = []
for name in DELIVERABLES:
    text, problem = read_regular(OUTPUT / name)
    texts[name] = text
    if problem:
        problems.append(problem)

if problems:
    write({"reward": 0.0, "score_before_rounding": 0.0, "exact_match": False, "reason": "; ".join(problems)})
else:
    result = score_output_bundle(
        candidate_subset_csv=texts["hpyl_nsaid_subset.csv"],
        candidate_summary_csv=texts["sensitivity_summary.csv"],
        reference_subset_csv=reference_subset,
        reference_summary_csv=reference_summary,
    )
    write({"reward": result.score, "score_before_rounding": result.score, "exact_match": result.passed,
           "reason": result.reason, "gates": result.details})
