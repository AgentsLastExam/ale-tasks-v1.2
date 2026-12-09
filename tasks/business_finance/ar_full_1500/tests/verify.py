"""Score the collected output/ against assets/reference.json (see ar_score.py for the rules).

A separate verifier sees only the collected output directory; the reference stays in tests/.
"""

import json
import sys
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ar_score import score  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/business_finance/ar_full_1500/base/output")

reference = json.loads(Path("assets/reference.json").read_text(encoding="utf-8"))
write(score(OUTPUT, reference))
