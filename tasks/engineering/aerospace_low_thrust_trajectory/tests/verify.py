"""Score the four collected output files with v1.1's scorer (score_outputs.py, tier3_contract.py).

As in v1.1's evaluate(), a missing output file scores 0, and the score is binary. The reference
(Tier 1/2 values, the Tier 2 trajectory and the 344.44 kg Tier 3 fuel incumbent) is this
verifier's own copy in assets/; v1.1 decrypted it inside the agent's task directory. Malformed
outputs end in the scorer's ValueError or ArithmeticError and score 0; anything else is a
verifier error, never a silent 0.
"""

import time
from pathlib import Path

from orbit_verify import write
from score_outputs import REQUIRED_FILES, score_submission

OUTPUT = Path("/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/output")
REFERENCE = Path("assets")

reference = {name: (REFERENCE / name).read_bytes() for name in REQUIRED_FILES}
missing = [name for name in REQUIRED_FILES if not (OUTPUT / name).is_file()]
if missing:
    write({"reward": 0.0, "failures": [f"missing output file: {name}" for name in missing]})
else:
    candidate = {name: (OUTPUT / name).read_bytes() for name in REQUIRED_FILES}
    started = time.monotonic()
    report = score_submission(candidate, reference)
    write({
        "reward": report.score,
        "failures": list(report.failures),
        "scoring_seconds": round(time.monotonic() - started, 1),
    })
