"""Score results.json against the reference the reference solution computes (assets/reference.json).

v1.1's hidden reference matched no reading of the instruction; the reference is now the output
of solution/solve.R, which implements the instruction step by step. A separate
verifier reads only the collected results.json.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import score_output_bundle

OUTPUT = Path("/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/output")

report = score_output_bundle(results_path=OUTPUT / "results.json",
                             reference_path=Path("assets/reference.json"))
write({"reward": float(report.pop("score")), **report})
