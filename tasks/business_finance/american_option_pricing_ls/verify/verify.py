"""Apply the unchanged v1.1 American option scorer to the submitted outputs."""

from pathlib import Path
from score_american_option_outputs import (
    REQUIRED_OUTPUT_FILES,
    REQUIRED_REFERENCE_FILES,
    score_submission,
)
from ale_verify import write

OUTPUT = Path("/home/user/american_option_pricing_ls/base/output")
REFERENCE = Path("assets")


def read_files(directory: Path, names: tuple[str, ...]) -> dict[str, bytes]:
    return {name: (directory / name).read_bytes() for name in names if (directory / name).exists()}


def main() -> None:
    outputs = read_files(OUTPUT, REQUIRED_OUTPUT_FILES)
    references = read_files(REFERENCE, REQUIRED_REFERENCE_FILES)
    verification = {}
    try:
        report = score_submission(outputs, references)
    except Exception as exc:
        verification["v1_1_score"] = {"score": 0.0, "diagnostic": str(exc)[:1000]}
    else:
        verification["v1_1_score"] = {"score": report.score}
        for name in ("tier1", "tier2", "tier3"):
            verification.setdefault("measurements", {})[f"{name}_passed"] = float(
                getattr(report, name).passed
            )
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
