"""Score the collected MoSe2 deliverables with score_mose2.py (evidence gates, then v1.1's score).

This separate verifier sees only the declared artifacts, its own copy of v1.1's reference
spectrum (assets/reference/absorption_eh.dat), which v1.1 decrypted into the agent's VM to grade,
and the PBE+SOC bands at K of the staged structure (assets/reference/pbe_soc_bands_k.dat). A gate
the output fails scores 0 for the components it guards; anything else that goes wrong is a
verifier error.
"""

import math
from pathlib import Path

from orbit_verify import write
from score_mose2 import score

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output")


def jsonable(value):
    """JSON-safe copy of the report: plain floats, non-finite numbers as strings."""
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


reward, report = score(OUTPUT, Path("assets/reference/absorption_eh.dat"),
                       Path("assets/reference/pbe_soc_bands_k.dat"))
write({"reward": min(1.0, max(0.0, float(reward))), "report": jsonable(report)})
