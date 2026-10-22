"""Apply the unchanged v1.1 DICOM and independent Octave replay evaluator."""

import json
from pathlib import Path
import subprocess
import tempfile
from ale_verify import write

OUTPUT = Path("/home/user/prostate_imrt_matrad_reproduction/base/output")
REFERENCE = Path("assets")


def main():
    if not all(
        (
            (OUTPUT / name).exists()
            for name in ("RTPLAN.dcm", "RTDOSE.dcm", "RTSTRUCT_corrected.dcm")
        )
    ):
        result = {"pass": False, "reason": "missing required DICOM output"}
    else:
        with tempfile.TemporaryDirectory(prefix="prostate-score-") as tmp:
            score_file = Path(tmp) / "score.json"
            try:
                completed = subprocess.run(
                    [
                        "/opt/rtplan-matrad/bin/python",
                        "evaluate.py",
                        "--submission",
                        str(OUTPUT),
                        "--reference",
                        str(REFERENCE),
                        "--out",
                        str(score_file),
                    ],
                    check=False,
                )
            except OSError:
                result = {"pass": False, "reason": "could not start scorer"}
            else:
                if completed.returncode:
                    result = {"pass": False, "reason": "scorer failed"}
                else:
                    try:
                        result = json.loads(score_file.read_text())
                    except (OSError, ValueError):
                        result = None
                    if result is None:
                        result = {"pass": False, "reason": "missing or invalid score"}
    total = int(result.get("total_score", 0))
    passed = bool(result.get("pass", False)) and total >= 70
    verification = {}
    verification["v1_1_score"] = {"score": float(passed), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
