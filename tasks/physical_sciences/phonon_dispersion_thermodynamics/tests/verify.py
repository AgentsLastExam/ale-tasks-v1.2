"""Score the five deliverables only after validating the staged private reference."""

from pathlib import Path

from orbit_verify import write
from verify_outputs import evaluate_output_tree

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output")

report = evaluate_output_tree(OUTPUT, Path("assets/reference"))
write({"reward": float(report.pop("score")), **report})
