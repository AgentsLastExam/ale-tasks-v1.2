"""Run the original v1.1 trajectory reference validation and scorer."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from tasks.engineering.aerospace_low_thrust_trajectory.scripts.score_outputs import (
    REQUIRED_FILES,
    EvaluatorReferenceError,
    score_submission,
    validate_reference,
)

OUTPUT = Path("/home/user/aerospace_low_thrust_trajectory/base/output")
REFERENCE = Path("assets")


def main():
    reference = {}
    for name in REQUIRED_FILES:
        path = REFERENCE / name
        if not path.is_file():
            raise EvaluatorReferenceError(f"Missing evaluator reference file: {path}")
        try:
            reference[name] = path.read_bytes()
        except FileNotFoundError as error:
            raise EvaluatorReferenceError(
                f"Missing evaluator reference file: {path}"
            ) from error
    validate_reference(reference)
    output = {}
    for name in REQUIRED_FILES:
        path = OUTPUT / name
        if not path.is_file():
            report = None
            break
        try:
            output[name] = path.read_bytes()
        except FileNotFoundError:
            report = None
            break
    else:
        report = score_submission(output, reference)
    verification = Verification()
    verification.check(
        "v1_1_score",
        CheckResult(report.score, raw_value=report.to_dict())
        if report is not None
        else CheckResult(0.0),
    )
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
