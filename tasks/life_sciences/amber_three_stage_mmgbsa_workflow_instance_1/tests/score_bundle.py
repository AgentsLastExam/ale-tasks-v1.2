"""Score the four delivered files (v1.1's scripts/verify_submission.py, 2e91edd).

All or nothing, as in v1.1: exactly the four required files, the three scripts pass the static
workflow checks, and the report passes the report checks (workflow_checks.py). Any exception
raised while reading the agent's files (deeply nested shell text, a pathological mask) scores 0
with the reason; v1.1 let such an exception escape and the evaluation failed.
"""

from __future__ import annotations

from typing import Mapping

from workflow_checks import check_results, check_workflow, parse_delta_total

REQUIRED_FILES = (
    "submit_min.sh",
    "submit_prod.sh",
    "submit_mmgbsa.sh",
    "FINAL_RESULTS_MMGBSA.dat",
)
IGNORED_FILENAMES = {".gitkeep"}


def _evaluate(files: Mapping[str, str], present_files: list[str], reference: dict, diagnostics: dict) -> list[str]:
    reasons: list[str] = []
    visible = sorted(name for name in present_files if name not in IGNORED_FILENAMES)
    expected = sorted(REQUIRED_FILES)
    missing = sorted(set(expected) - set(visible))
    if missing:
        reasons.append(f"missing_required_files:{missing}")
    if visible != expected:
        reasons.append("output file set must contain exactly the four required files")
    for name in REQUIRED_FILES:
        if name not in files:
            reasons.append(f"missing {name}")
    reasons.extend(check_workflow(dict(files), diagnostics["workflow"]))
    if "FINAL_RESULTS_MMGBSA.dat" in files:
        reasons.extend(check_results(files["FINAL_RESULTS_MMGBSA.dat"], reference, dict(files), diagnostics["errors_by_backend"]))
    return list(dict.fromkeys(reasons))


def evaluate_output_bundle(
    files: Mapping[str, str], *, present_files: list[str], reference: dict
) -> dict:
    diagnostics = {"workflow": {}, "errors_by_backend": {}}
    try:
        reasons = _evaluate(files, present_files, reference, diagnostics)
    except Exception as error:  # noqa: BLE001 - an unreadable deliverable scores 0, not a crash
        reasons = [f"unscorable deliverable: {type(error).__name__}: {str(error)[:300]}"]
    passed = not reasons
    try:
        delta = parse_delta_total(files.get("FINAL_RESULTS_MMGBSA.dat"))
    except Exception:  # noqa: BLE001
        delta = None
    return {"score": 1.0 if passed else 0.0, "passed": passed, "reasons": reasons,
            "delta_total": delta, "diagnostics": diagnostics}
