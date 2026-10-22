"""Apply the original v1.1 Atwood replication evaluator."""

from pathlib import Path
from score_outputs import score
from ale_verify import write

OUTPUT = Path("/home/user/atwood_2022_measles_vaccine_reproduction/base/output")
REFERENCE = Path("assets")


def main() -> None:
    try:
        result = score(OUTPUT, REFERENCE)
    except Exception:
        result = {"score": 0.0}
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
