"""Score the five deliverables with v1.1's scripts/verify_outputs.py, unchanged, against the
output of the reference solution (assets/reference/).

v1.1's hidden reference counted every triangle whose two lowest corner frequencies tie twice,
so no correct implementation could pass; the reference is now solution/solve.py's
output, which follows the conventions problem_spec.md now states.
"""

from pathlib import Path

from orbit_verify import write
from verify_outputs import evaluate_output_tree

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output")

report = evaluate_output_tree(OUTPUT, Path("assets/reference"))
write({"reward": float(report.pop("score")), **report})
