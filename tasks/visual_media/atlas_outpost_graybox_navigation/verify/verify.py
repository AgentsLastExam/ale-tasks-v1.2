"""Score the submitted project with the unchanged v1.1 verifier."""

from pathlib import Path
from ale_verify import write
from remote_score import json_safe, score_submission

OUTPUT = Path("C:\\Users\\User\\atlas_outpost_graybox_navigation\\base\\output")


def main():
    try:
        result = json_safe(score_submission(OUTPUT))
    except Exception as exc:
        result = {"score": 0.0, "error": str(exc)}
    verification = {}
    verification["v1_1_score"] = {"score": float(result.get("score", 0.0)), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
