"""Score output/predictions.csv against this verifier's own copy of the gold standard.

The deliverable must be a regular file: a missing path, a link (ALE does not collect links), a
directory, a named pipe or anything else scores 0 with the reason, without reading from it, as
does a file larger than 10 MB (a valid one is about 35 KB) and every rejection score_predictions
reports. The gold standard is assets/gold_standard.csv; v1.1 decrypted it into the agent's VM
before grading. A problem with the gold standard raises, which is a verifier error, never a 0.
"""

import stat
from pathlib import Path

from orbit_verify import write
from score_predictions import LABELS, parse_table, score

OUTPUT = Path("/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output/predictions.csv")
GOLD = Path("assets/gold_standard.csv")
MAX_BYTES = 10_000_000

gold_text = GOLD.read_text(encoding="utf-8")
if len(parse_table(gold_text, LABELS)) != 1117:  # a broken gold standard raises here, every time
    raise RuntimeError(f"{GOLD} does not hold 1117 rows")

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
    write(score(OUTPUT.read_bytes(), gold_text))
