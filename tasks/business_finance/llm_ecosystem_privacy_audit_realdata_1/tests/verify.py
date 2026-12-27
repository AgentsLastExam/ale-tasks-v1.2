"""Score the two collected deliverables (tests/score_outputs.py says how).

A separate verifier reads only the collected files and copies of the inputs in assets/, from
which it computes the expected values; v1.1's reference archive sat beside the agent's inputs.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import score_outputs

OUTPUT = Path("/media/user/data/agenthle/business_finance/llm_ecosystem_privacy_audit_realdata_1/base/output")

report = score_outputs(OUTPUT / "policy_violations.json", OUTPUT / "cross_domain_exposure_report.csv",
                       Path("assets"))
write({"reward": float(report.pop("score")), **report})
