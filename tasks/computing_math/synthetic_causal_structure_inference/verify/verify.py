"""Run the original v1.1 synthetic-causality evaluator."""

import contextlib
import json
from pathlib import Path
from score_outputs import evaluate_submission_json
from ale_verify import write

ROOT = Path("/home/user/synthetic_causal_structure_inference/base")


def main() -> None:
    score = 0.0
    aggregate = {}
    with contextlib.suppress(Exception):
        output = json.loads((ROOT / "output/submission.json").read_text(encoding="utf-8"))
        reference_path = Path("assets/gold_standard_submission.json")
        reference = json.loads(reference_path.read_text(encoding="utf-8"))
        aggregate = evaluate_submission_json(output, reference)["aggregate"]
        score = float(aggregate["overall_score"])
    verification = {}
    check = {"score": score, "raw_value": aggregate}
    verification["v1_1_score"] = check
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
