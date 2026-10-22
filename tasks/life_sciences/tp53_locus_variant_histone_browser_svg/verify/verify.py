"""Run the v1.1 genome-browser SVG scorer for its selected base variant."""

import json
from pathlib import Path
from score_svg import score_svg_bytes
from ale_verify import write

ROOT = Path("/home/user/tp53_locus_variant_histone_browser_svg/base")


def main() -> None:
    score = 0.0
    checks = {}
    try:
        output = (ROOT / "output/output.svg").read_bytes()
        reference = json.loads(Path("assets/expected_view.json").read_bytes())
    except (OSError, ValueError):
        pass
    else:
        result = score_svg_bytes(output, reference)
        score = result.score
        checks = result.checks
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": checks}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
