"""Score the submitted model with the original v1.1 evaluator."""

from pathlib import Path
from ale_verify import write
from score_outputs import score_submission

ROOT = Path("/home/user/mp_checkpoint_consolidation_v2/base")


def main():
    if not (ROOT / "output/model.safetensors").exists():
        result = {"score": 0.0, "error": "missing model.safetensors"}
    else:
        result = score_submission(
            submission_dir=ROOT / "output",
            reference_dir=Path("assets"),
            reference_model_dir=ROOT / "input/reference_model",
        )
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
