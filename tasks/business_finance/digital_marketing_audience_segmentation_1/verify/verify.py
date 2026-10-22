"""Compare segmentation outputs with the unchanged v1.1 weighted scorer."""

from pathlib import Path
from evaluate_segmentation import score_segmentation
from ale_verify import write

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
                verification = {}
                verification["v1_1_score"] = {"score": 0.0}
                verification["overall"] = verification["v1_1_score"]["score"]
                write(verification)
                return
    report = score_segmentation(**values)
    verification = {}
    verification["v1_1_score"] = {"score": report["score"]}
    for name, value in report["details"].items():
        if isinstance(value, (float, int)):
            verification.setdefault("measurements", {})[name] = float(value)
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
