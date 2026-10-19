"""Run the v1.1 exact-diagonalization verifier on the episode artifacts."""

from pathlib import Path

from verify_outputs import REQUIRED_OUTPUT_FILES, score_submission

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/exact_diag_heisenberg_j1j2/base/output")
REFERENCE = Path("assets/reference_outputs")
METADATA = Path("assets/metadata/verification_targets.json")


def main() -> None:
    verification = Verification()
    # v1.1 returns zero when an output or hidden reference cannot be retrieved.
    missing = any(
        not (root / name).is_file()
        for root in (OUTPUT, REFERENCE)
        for name in REQUIRED_OUTPUT_FILES
    )
    if missing or (METADATA.exists() and not METADATA.is_file()):
        verification.check("v1_1_score", CheckResult(0.0))
    else:
        try:
            # The original evaluator allows the metadata file to be absent.
            report = score_submission(OUTPUT, REFERENCE, METADATA if METADATA.exists() else None)
        except Exception:
            verification.check("v1_1_score", CheckResult(0.0))
        else:
            verification.check("v1_1_score", CheckResult(report.score))
            for name in ("tier1", "tier2", "tier3"):
                verification.stat(f"{name}_passed", float(getattr(report, f"{name}_passed")))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
