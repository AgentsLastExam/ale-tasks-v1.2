"""Score the eight deliverables in output/ with score_outputs.py against assets/expectations.json.

Separate verification: the verifier sees only the collected artifacts (ALE does not collect links),
and the expectation tables exist only here; v1.1 decrypted its reference into the agent's VM before
grading, where a link or an unencrypted replacement archive scored 1.0. Only a restricted child
can execute submitted code. Broken tables or isolation setup are verifier errors, never a 0.
"""

import json
from pathlib import Path

from orbit_verify import write
from replay import isolated_runner
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output")
EXPECTATIONS = Path("assets/expectations.json")

expectations = json.loads(EXPECTATIONS.read_text(encoding="utf-8"))
for key in ("alphas", "acf_alpha50", "tier1"):
    if key not in expectations:
        raise RuntimeError(f"{EXPECTATIONS} has no {key!r}")
if "50.0" not in expectations["alphas"] or "A" not in expectations["acf_alpha50"]:
    raise RuntimeError(f"{EXPECTATIONS} lacks the alpha = 50 tables")

write(score(OUTPUT, expectations, isolated_runner))
