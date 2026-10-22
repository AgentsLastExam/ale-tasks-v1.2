"""Run the release's five-phase QM9 verifier and record its weighted score."""

import json
import subprocess
import sys
from pathlib import Path
from ale_verify import write

OUTPUT = Path("C:\\Users\\User\\qm9_mmff94_forcefield_survey_1\\base\\output")
REFERENCE = Path("assets")


def extract_json_payload(stdout: str):
    """Use the last valid JSON line, as the original evaluator does."""
    for line in reversed([line.strip() for line in stdout.splitlines() if line.strip()]):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError('No JSON payload found in verifier stdout')


def main() -> None:
    if not REFERENCE.is_dir():
        raise RuntimeError("Missing evaluator reference")
    if not OUTPUT.is_dir():
        result = {"score": 0.0, "reason": "missing output directory"}
        score = 0.0
    else:
        process = subprocess.run(
            [
                sys.executable,
                "score_native.py",
                "--agent",
                str(OUTPUT),
                "--reference",
                str(REFERENCE),
            ],
            capture_output=True,
            text=True,
            timeout=540,
            check=False,
        )
        if process.returncode:
            raise RuntimeError(f"QM9 verifier failed: {process.stderr[-2000:]}")
        try:
            result = extract_json_payload(process.stdout)
            score = float(result.get("score", 0.0))
            if result.get("error") or not 0 <= score <= 1:
                raise ValueError("invalid score or verifier error")
        except (ValueError, TypeError) as error:
            raise RuntimeError("QM9 verifier returned an invalid result") from error
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
