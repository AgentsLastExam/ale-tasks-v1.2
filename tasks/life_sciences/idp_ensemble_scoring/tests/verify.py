"""Verify idp_ensemble_scoring in a separate verifier: score the collected Final_Output.csv.

Only output/Final_Output.csv is collected (links never are); score_idp.py gives the rule and
assets/Expected_Final_Output.csv is the reference. Nothing the agent wrote is imported or run.
"""

from pathlib import Path

from orbit_verify import write
from score_idp import score

DELIVERY = Path("/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output/Final_Output.csv")

write(score(DELIVERY, Path("assets/Expected_Final_Output.csv")))
