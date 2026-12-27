"""Score collected data only. Verification failures must not produce a reward."""

import sys
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_american_option_outputs import REQUIRED_OUTPUT_FILES, score_submission

OUTPUT = Path("/media/user/data/agenthle/business_finance/american_option_pricing_ls/base/output")
REFERENCE = Path(__file__).resolve().parent / "assets"


def payloads(root: Path) -> dict[str, bytes]:
    return {name: (root / name).read_bytes() for name in REQUIRED_OUTPUT_FILES if (root / name).is_file()}


def main():
    report = score_submission(payloads(OUTPUT), payloads(REFERENCE))
    write({"reward": report.score, "report": report.to_dict()})


if __name__ == "__main__":
    main()
