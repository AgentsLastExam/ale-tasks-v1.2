"""Score the six collected deliverables with score_climate.py (v1.1's checks, recalibrated).

This separate verifier reads only the declared artifacts and its own assets: the truth (CESM2
ssp245 r10i1p1f1, months 901-1020, made by assets/truth/make_truth.py), the two other members,
the training climatology, the grid and the raw content of the three preprocessing tensors
(assets/tensors, made from data.zarr by make_tensors.py). v1.1 ran its verifier through
software/ wrappers and an input/metadata.json that the agent could rewrite.
"""

from pathlib import Path

from orbit_verify import write
from score_climate import score

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/climate_prediction/base/output")

reward, report = score(OUTPUT, Path("assets"))
write({"reward": reward, "report": report})
