"""Apply the original v1.1 scorer to this episode's output."""

from pathlib import Path
from ale_verify import write
from score_particle_filter_outputs import (
    OPTIONAL_OUTPUT_FILES,
    REQUIRED_OUTPUT_FILES,
    REQUIRED_REFERENCE_FILES,
    score_submission,
)

OUTPUT = Path("/home/user/particle_filter_nonlinear_tracking/base/output")
REFERENCE = Path("assets")


def read_files(directory: Path, names: tuple[str, ...]) -> dict[str, bytes]:
    return {
        name: (directory / name).read_bytes()
        for name in names
        if (directory / name).exists()
    }


def main() -> None:
    output_names = (*REQUIRED_OUTPUT_FILES[:-1], *OPTIONAL_OUTPUT_FILES, REQUIRED_OUTPUT_FILES[-1])
    outputs = read_files(OUTPUT, output_names)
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
