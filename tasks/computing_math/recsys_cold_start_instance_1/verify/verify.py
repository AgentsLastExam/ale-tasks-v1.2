"""Apply the original v1.1 recommender scoring functions."""

from pathlib import Path
from ale_verify import write
from score_outputs import REQUIRED_OUTPUT_FILES, score_submission

ROOT = Path("/home/user/recsys_cold_start_instance_1/base")


def main() -> None:
    score = 0.0
    passed = {}
    try:
        outputs = {}
        for name in REQUIRED_OUTPUT_FILES:
            try:
                outputs[name] = (ROOT / "output" / name).read_bytes()
            except Exception:
                pass
        result = score_submission(
            interactions_payload=(ROOT / "input/interactions.csv").read_bytes(),
            item_metadata_payload=(ROOT / "input/item_metadata.csv").read_bytes(),
            reference_cold_payload=Path("assets/predictions_cold.csv").read_bytes(),
            output_payloads=outputs,
        )
        score = float(result["score"])
        passed = {k: bool(v.get("passed")) for k, v in result["criteria"].items()}
    except Exception:
        pass
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": passed}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
