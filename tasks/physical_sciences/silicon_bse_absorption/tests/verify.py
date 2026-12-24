"""Score the collected silicon GW-BSE deliverables with score_silicon_bse.py (evidence gates, then
v1.1's score).

This separate verifier runs in a new Sandbox of the Task's image, which provides the QE pw.x it
runs for its own LDA bands, and sees only the declared artifacts and assets/: in verifier/ the
staged pseudopotential and structure and its own bare exchange and Vxc at Gamma
(gamma_x_vxc.json); in reference/ v1.1's reference spectrum (absorption_eh.dat, the output of
BerkeleyGW's public silicon example), which v1.1 decrypted into the agent's VM to grade. A gate
the output fails scores 0 for the components it guards; anything else that goes wrong is a
verifier error.
"""

import math
import json
import sys
from pathlib import Path

from orbit_verify import write
from score_silicon_bse import score
from replay_runtime import VerificationIncomplete

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output")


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


def main():
    try:
        reward, report = score(OUTPUT, Path("assets").resolve())
    except VerificationIncomplete as exc:
        print(json.dumps({"verification_error": str(exc), "report": jsonable(exc.report)}), file=sys.stderr)
        return 1
    write({"reward": min(1.0, max(0.0, float(reward))), "report": jsonable(report)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
