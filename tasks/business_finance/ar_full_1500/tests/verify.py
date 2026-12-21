"""Score the collected output/ against assets/reference.json and coverage.json.

A separate verifier sees only the collected output directory; the reference stays in tests/.
"""

import json
import sys
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ar_score import COVERAGE, filing_years, norm_key, score

OUTPUT = Path("/media/user/data/agenthle/business_finance/ar_full_1500/base/output")

reference = json.loads(Path("assets/reference.json").read_text(encoding="utf-8"))
years = filing_years(reference["files"])
if not all(norm_key(stock) in years for stock in COVERAGE["panels"]):
    raise ValueError("the filing manifest does not cover the audited issuer panels")
write(score(OUTPUT, reference))
