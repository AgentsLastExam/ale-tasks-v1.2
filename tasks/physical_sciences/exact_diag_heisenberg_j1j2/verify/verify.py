"""Run the v1.1 exact-diagonalization verifier on the episode artifacts."""

from pathlib import Path
from verify_outputs import REQUIRED_OUTPUT_FILES, score_submission
from ale_verify import write

OUTPUT = Path("/home/user/exact_diag_heisenberg_j1j2/base/output")
REFERENCE = Path("assets/reference_outputs")
METADATA = Path("assets/metadata/verification_targets.json")


def main() -> None:
    verification = {}
    missing = any(
        (
            not (root / name).is_file()
            for root in (OUTPUT, REFERENCE)
            for name in REQUIRED_OUTPUT_FILES
        )
    )
    if missing or (METADATA.exists() and (not METADATA.is_file())):
        verification["v1_1_score"] = {"score": 0.0}
    else:
        try:
            report = score_submission(OUTPUT, REFERENCE, METADATA if METADATA.exists() else None)
        except Exception:
            verification["v1_1_score"] = {"score": 0.0}
        else:
            verification["v1_1_score"] = {"score": report.score}
            for name in ("tier1", "tier2", "tier3"):
                verification.setdefault("measurements", {})[f"{name}_passed"] = float(
                    getattr(report, f"{name}_passed")
                )
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
