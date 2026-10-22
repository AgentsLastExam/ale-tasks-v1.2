"""Apply the original v1.1 mask mandate evaluator."""

import contextlib
from pathlib import Path
from ale_verify import write
from score_outputs import score_output_bundle

OUTPUT = Path("/home/user/public_health_mask_mandate_ratio/base/output/results.json")


def main() -> None:
    score = 0.0
    with contextlib.suppress(Exception):
        score = float(
            score_output_bundle(
                results_path=OUTPUT, reference_path=Path("assets/reference_output.json")
            ).get("score", 0.0)
        )
    verification = {}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
