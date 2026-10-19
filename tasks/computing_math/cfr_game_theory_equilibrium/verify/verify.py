"""Apply the original v1.1 CFR evaluator to the produced results."""

from pathlib import Path

from score_outputs import score_submission_texts

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/cfr_game_theory_equilibrium/base/output/results.json")


def main() -> None:
    if OUTPUT.is_file():
        try:
            text = OUTPUT.read_bytes().decode("utf-8-sig")
        except (OSError, UnicodeError):
            text = ""
    else:
        text = ""
    report = score_submission_texts(text)
    verification = Verification()
    verification.check("v1_1_score", CheckResult(report.score))
    for name in ("tier1", "tier2", "tier3"):
        verification.stat(f"{name}_passed", float(getattr(report, f"{name}_passed")))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
