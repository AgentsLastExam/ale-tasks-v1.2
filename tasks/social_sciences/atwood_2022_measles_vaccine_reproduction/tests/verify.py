"""Verify the six report files against the Table 2 references and report contracts."""

from pathlib import Path

from orbit_verify import write
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/output")

report = score(OUTPUT, Path("assets/hidden_gold"))
write({"reward": float(report["score"]), **{k: v for k, v in report.items() if k != "score"}})
