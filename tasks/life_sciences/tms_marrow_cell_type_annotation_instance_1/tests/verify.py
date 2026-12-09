"""Score output/predictions.csv against this verifier's own copy of the reference labels.

The deliverable must be a regular file: a missing path, a link (ALE does not collect links), a
directory, a named pipe or anything else scores 0 with the reason, without reading from it, as does a
file larger than 20 MB (a valid one is about 0.75 MB). Everything score_predictions rejects scores 0
with the reason. The reference is assets/ground_truth.csv, v1.1's file; v1.1 decrypted it into the
agent's VM before grading. A problem with the reference raises, which is a verifier error, never a 0.
"""

import stat
from pathlib import Path

from orbit_verify import write
from score_predictions import reference_table, score

OUTPUT = Path(
    "/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv"
)
REFERENCE = Path("assets/ground_truth.csv")
MAX_BYTES = 20_000_000

reference_text = REFERENCE.read_text(encoding="utf-8")
if len(reference_table(reference_text)) != 14517:  # a broken reference raises here, every time
    raise RuntimeError(f"{REFERENCE} does not hold 14517 cells")

try:
    info = OUTPUT.lstat()
except FileNotFoundError:
    info = None
if info is None:
    write({"reward": 0.0, "error": f"missing output: {OUTPUT}"})
elif not stat.S_ISREG(info.st_mode):
    write({"reward": 0.0, "error": f"output is not a regular file: {OUTPUT}"})
elif info.st_size > MAX_BYTES:
    write({"reward": 0.0, "error": f"output is {info.st_size} bytes, more than {MAX_BYTES}"})
else:
    write(score(OUTPUT.read_bytes(), reference_text))
