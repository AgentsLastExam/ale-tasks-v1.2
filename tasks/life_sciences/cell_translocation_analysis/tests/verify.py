"""Score the four deliverables with score_outputs.py against this verifier's own reference.

assets/reference_nuclei.csv holds the 4,860 nuclei of v1.1's released CellProfiler reference
(centre, nuclear and cytoplasm mean GFP); assets/Translocation_doses_and_controls.csv is a copy of
the input metadata. A scorer failure on a malformed submission scores 0 with the error recorded
(v1.1 crashed on a non-finite ImageNumber).
"""

import math
from pathlib import Path

from orbit_verify import write
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base/output")
ASSETS = Path("assets")


def clean(value):
    """JSON-safe copy of the details: plain types, non-finite numbers as null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return int(value)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return number if math.isfinite(number) else None


try:
    result = clean(score(OUTPUT, ASSETS / "reference_nuclei.csv", ASSETS / "Translocation_doses_and_controls.csv"))
except Exception as exc:  # noqa: BLE001 - a scorer crash is a 0, never a silent pass
    result = {"reward": 0.0, "reason": f"scorer error: {exc!r}"}
write(result)
