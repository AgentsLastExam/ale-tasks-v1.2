"""Compare segmentation outputs with the unchanged v1.1 weighted scorer."""

from pathlib import Path

from evaluate_segmentation import score_segmentation

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/digital_marketing_audience_segmentation_1/base/output")
REFERENCE = Path("assets")
FILES = {
    "seg": "segment_definition.json",
    "roster": "audience_roster.csv",
    "overlap": "overlap_report.tsv",
}


def main() -> None:
    values = {}
    for kind, directory in (("out", OUTPUT), ("ref", REFERENCE)):
        for prefix, name in FILES.items():
            try:
                values[f"{prefix}_{kind}"] = (directory / name).read_bytes().decode("utf-8")
            except (OSError, UnicodeError):
                # The original returns zero when an output or reference cannot be read.
                verification = Verification()
                verification.check("v1_1_score", CheckResult(0.0))
                verification.aggregate("overall", inputs=["v1_1_score"])
                verification.write()
                return
    report = score_segmentation(**values)
    verification = Verification()
    verification.check("v1_1_score", CheckResult(report["score"]))
    for name, value in report["details"].items():
        if isinstance(value, (float, int)):
            verification.stat(name, float(value))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
