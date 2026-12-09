"""Score the six report files with v1.1's scripts/score_outputs.py, as corrected there."""

from pathlib import Path

from orbit_verify import write
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/output")

report = score(OUTPUT, Path("assets/hidden_gold"))
write({"reward": float(report["score"]), **{k: v for k, v in report.items() if k != "score"}})
