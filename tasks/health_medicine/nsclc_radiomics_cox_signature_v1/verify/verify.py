import json
"""Apply the unchanged v1.1 held-out radiomics risk scorer."""

from pathlib import Path
from ale_verify import write
from verify_outputs import verify

ROOT = Path("/home/user/nsclc_radiomics_cox_signature_v1/base")


def main() -> None:
    try:
        result = verify(ROOT / "output", Path("assets/reference").resolve())
    except Exception:
        result = {"score": 0.0}
    score = float(result["score"])
    try:
        json.dumps(result, allow_nan=False)
        check = {"score": score, "raw_value": result}
    except ValueError:
        check = {"score": score}
    verification = {}
    verification["v1_1_score"] = check
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
