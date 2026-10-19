"""Apply the original v1.1 yeast colony evaluator."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_colonies import score_colony_outputs

OUTPUT = Path("/home/user/yeast_colony_detection/base/output")


def main() -> None:
    score = 0.0
    reason = "missing or unreadable output"
    answer = OUTPUT / "answer.json"
    measurements = OUTPUT / "measurements/RedColonies.csv"
    reference = Path("assets/RedColonies.csv")
    if all(path.is_file() or path.is_dir() for path in (answer, measurements)):
        if not (reference.is_file() or reference.is_dir()):
            raise RuntimeError(f"evaluator-controlled reference missing: {reference}")
        result = score_colony_outputs(
            answer.read_bytes().decode("utf-8"),
            measurements.read_bytes().decode("utf-8"),
            reference.read_bytes().decode("utf-8"),
        )
        score = float(result.score)
        reason = result.reason
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score, raw_value={"reason": reason}))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
