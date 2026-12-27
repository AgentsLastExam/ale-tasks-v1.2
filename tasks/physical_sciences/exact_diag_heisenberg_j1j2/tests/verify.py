"""Score the four deliverables in output/ with score_outputs.py against assets/reference_outputs/.

Separate verification: the verifier sees only the four collected files (ALE does not collect links),
and v1.1's reference outputs exist only here. v1.1 decrypted its reference into the agent's own VM
before grading and read the deliverables there by path, so links into it, or an unencrypted
reference.7z written over the agent-owned archive, scored 1.0. Nothing the agent wrote is imported
or run. A missing or broken reference raises, which is a verifier error, never a 0.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import load_reference, score

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output")

reference = load_reference(Path("assets/reference_outputs"))
write(score(OUTPUT, reference))
