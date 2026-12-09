"""Score the three outputs as v1.1's evaluate() did.

verify_ab_test_outputs.py is v1.1's scripts/ file, except that the assignment table may hold
rows beyond the six required ones and confidence-interval bounds must match to the precision
they are written with (v1.1 allowed 0.001, which passed the pooled intervals the instruction
excludes). It runs as v1.1 ran it, under Ubuntu 22.04's system
Python 3.10 with --external-report, but over pristine copies of the two input files it reads
(assets/input) and the decrypted v1.1 reference (assets/reference) rather than the live VM.
Its deterministic checks give up to 0.8; the report's 0.2 comes from v1.1's report judge
(report_judge.py). A report longer than the Judge's input limit (MAX_REPORT_CHARS, ten times
the longest v1.1 report) earns no report credit; v1.1 failed verification instead. As in v1.1, a
scorer failure, malformed scorer output or a judge failure raises, which fails verification
rather than scoring.
"""

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_judge import MAX_REPORT_CHARS, judge_report  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/output")


def _parse_json_stdout(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        raise ValueError("verifier returned empty stdout")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for line in reversed([line.strip() for line in text.splitlines() if line.strip()]):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError(f"unable to parse verifier JSON: {text[:1000]}")


def verify() -> dict[str, Any]:
    result = subprocess.run(
        [
            "/usr/bin/python3.10",
            "verify_ab_test_outputs.py",
            "--input-dir",
            "assets/input",
            "--reference-dir",
            "assets/reference",
            "--output-dir",
            str(OUTPUT),
            "--external-report",
            "--report-byte-limit",
            str(MAX_REPORT_CHARS * 4),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"digital marketing verifier failed: {(result.stderr or result.stdout or '')[:1000]}"
        )
    try:
        payload = _parse_json_stdout(result.stdout or "")
        score = float(payload["score"])
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            raise ValueError("score is not finite or outside [0, 1]")
        report_score = float(payload["component_scores"]["report"])
        if report_score not in {0.0, 0.2}:
            raise ValueError("invalid report component")
        missing_files = payload["missing_files"]
        if not isinstance(missing_files, list):
            raise ValueError("invalid missing file list")
        sample_bounds = tuple(payload["sample_bounds"])
        if len(sample_bounds) != 2 or not all(type(value) is int for value in sample_bounds):
            raise ValueError("invalid sample-size bounds")
        expected_lift = float(payload["primary_absolute_lift"])
        expected_recommendation = payload["expected_recommendation"]
        if not math.isfinite(expected_lift) or expected_recommendation not in {"ship", "hold"}:
            raise ValueError("invalid report reference facts")
        report_size = payload["report_size"]
        if type(report_size) is not int or report_size < 0:
            raise ValueError("invalid report size")
    except (ValueError, TypeError, KeyError) as exc:
        raise RuntimeError("invalid digital marketing verifier output") from exc

    if "report" in missing_files or report_size == 0:
        return {"reward": round(score - report_score, 10), "scorer": payload}
    path = OUTPUT / "experiment_report.md"
    text = None
    if report_size <= MAX_REPORT_CHARS * 4:
        text = path.read_bytes().decode("utf-8", errors="replace")
    if text is None or len(text) > MAX_REPORT_CHARS:
        reason = f"the report exceeds {MAX_REPORT_CHARS} characters, the Judge's input limit"
        receipt = {"passed": False, "reason": reason}
        reward = round(score - report_score, 10)
        return {"reward": reward, "scorer": payload, "report_judge": receipt}
    receipt = judge_report(
        path,
        text,
        sample_bounds=sample_bounds,
        expected_lift=expected_lift,
        expected_recommendation=expected_recommendation,
    )
    reward = round(score - report_score + (0.2 if receipt["passed"] else 0.0), 10)
    return {"reward": reward, "scorer": payload, "report_judge": receipt}


write(verify())
