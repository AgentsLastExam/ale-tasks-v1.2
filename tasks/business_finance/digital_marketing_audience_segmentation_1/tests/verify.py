"""Score the three collected deliverables against the reference in assets/.

assets/ holds the reference solution's outputs and the profiles the filter predicates are
evaluated on; a separate verifier reads only the collected output files. An unusable reference
raises, which is a verifier error, never a score.
"""

from pathlib import Path

from orbit_verify import write
from score_segmentation import load_reference, score

OUTPUT = Path("/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/output")

report = score(OUTPUT, load_reference(Path("assets")))
write({"reward": float(report.pop("score")), **report})
