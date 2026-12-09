"""Score the three deliverables with score_bundle.py (see its docstring for every check).

A separate verifier: it sees only the collected output files, and its references (the published
factors, the risk-free rate and an SEC XBRL snapshot) are its own copies in assets/.
"""

from pathlib import Path

from orbit_verify import write
from score_bundle import score

OUTPUT = Path("/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output")

report = score(OUTPUT, Path("assets"))
write({"reward": float(report.pop("reward")), **report})
