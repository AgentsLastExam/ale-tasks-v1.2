"""Score the collected problematic_structures.txt against the six-name key (assets/answer_key.txt).

A separate verifier sees only the declared artifact; score_plausibility.py gives the rule. A
fault in the reference assets raises, so it is a verifier error, never a score.
"""

import sys
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_plausibility import score  # noqa: E402

ANSWER = Path(
    "/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/output/problematic_structures.txt"
)

write(score(ANSWER, Path("assets/answer_key.txt"), Path("assets/input_files.json")))
