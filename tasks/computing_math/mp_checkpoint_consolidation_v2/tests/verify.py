"""Score model.safetensors with v1.1's scripts/score_outputs.py.

The reference model it loads is this verifier's own copy (assets/reference_model), never the
agent's input/reference_model: v1.1 executed the agent's copy of model.py, so planted code could
mark any checkpoint as passing.
"""

from pathlib import Path

from orbit_verify import write
from score_outputs import score_submission

OUTPUT = Path("/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/output")

report = score_submission(
    submission_dir=OUTPUT,
    reference_dir=Path("assets/reference").resolve(),
    reference_model_dir=Path("assets/reference_model").resolve(),
)
write({"reward": float(report["score"]), **{k: v for k, v in report.items() if k != "score"}})
