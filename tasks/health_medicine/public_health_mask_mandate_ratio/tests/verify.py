"""Compare the collected results.json with the separate reference for the specified analysis."""

from pathlib import Path

from orbit_verify import write
from score_outputs import score_output_bundle

OUTPUT = Path("/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base/output")

report = score_output_bundle(results_path=OUTPUT / "results.json",
                             reference_path=Path("assets/reference.json"))
write({"reward": float(report.pop("score")), **report})
