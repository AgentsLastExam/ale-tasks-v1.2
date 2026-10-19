"""Apply the original v1.1 Atwood replication evaluator."""

from pathlib import Path

from score_outputs import score

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/atwood_2022_measles_vaccine_reproduction/base/output")
REFERENCE = Path("assets")


def main() -> None:
    try:
        result = score(OUTPUT, REFERENCE)
    except Exception:
        # The v1.1 entrypoint returns zero when the score command fails.
        result = {"score": 0.0}
    verification = Verification()
    verification.check("v1_1_score", CheckResult(float(result["score"]), raw_value=result))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
