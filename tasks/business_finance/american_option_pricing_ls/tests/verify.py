"""Score the two output files with v1.1's scorer as corrected in score_american_option_outputs.py.

As in v1.1's evaluate(), a missing file is left out of the payloads for the scorer to judge, and
a scorer failure scores 0.
"""

import sys
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_american_option_outputs import score_submission  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/output")
FILES = ("results.json", "exercise_boundary_tier2.npy")


def payloads(root: Path) -> dict[str, bytes]:
    return {name: (root / name).read_bytes() for name in FILES if (root / name).exists()}


try:
    report = score_submission(payloads(OUTPUT), payloads(Path("assets")))
except Exception as exc:
    write({"reward": 0.0, "error": repr(exc)})
else:
    write({"reward": report.score, "report": report.to_dict()})
