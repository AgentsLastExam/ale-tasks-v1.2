from pathlib import Path

from ale_verify import CheckResult, Verification

from scoring import score_submission


OUTPUT = Path("/home/user/output")
REFERENCE = Path("assets")


def read_if_file(path: Path) -> bytes | None:
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None


output_payloads = {
    name: payload
    for name in ("results.json", "exercise_boundary_tier2.npy")
    if (payload := read_if_file(OUTPUT / name)) is not None
}
reference_payloads = {
    name: (REFERENCE / name).read_bytes()
    for name in ("results.json", "exercise_boundary_tier2.npy")
}
report = score_submission(output_payloads, reference_payloads)

verification = Verification()
verification.check("tier1", CheckResult(float(report.tier1.passed), report.tier1.reason, report.tier1.metrics))
verification.check("tier2", CheckResult(float(report.tier2.passed), report.tier2.reason, report.tier2.metrics))
verification.check("tier3", CheckResult(float(report.tier3.passed), report.tier3.reason, report.tier3.metrics))
verification.check("overall", CheckResult(report.score, "hierarchical tier score", report.to_dict()))
verification.stat("results_json_present", report.results_json_present)
verification.stat("boundary_present", report.boundary_present)
verification.write()
