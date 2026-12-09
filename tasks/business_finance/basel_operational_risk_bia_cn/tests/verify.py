"""Score the three outputs with v1.1's scripts/score_outputs.py, as corrected there.

assets/reference holds the gold files and the parameters workbook the capital fields are derived from.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/output")

report = score(OUTPUT, Path("assets/reference"))
write({"reward": float(report["score"]), **{k: v for k, v in report.items() if k != "score"}})
