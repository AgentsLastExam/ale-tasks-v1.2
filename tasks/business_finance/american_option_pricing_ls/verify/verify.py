import json
import math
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

try:
    submitted_evidence = json.loads((OUTPUT / "computation_evidence.json").read_text())
except (OSError, ValueError):
    submitted_evidence = {}
expected_evidence = json.loads((REFERENCE / "computation_evidence.json").read_text())


def numeric_vector(key: str, length: int, tolerances: float | list[float]) -> bool:
    actual = submitted_evidence.get(key)
    expected = expected_evidence[key]
    if not isinstance(actual, list) or len(actual) != length:
        return False
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in actual):
        return False
    values = [float(x) for x in actual]
    limits = [float(tolerances)] * length if isinstance(tolerances, (int, float)) else tolerances
    return len(limits) == length and all(math.isfinite(x) for x in values) and all(
        abs(a - e) <= limit for a, e, limit in zip(values, expected, limits)
    )


def histogram_matches(key: str, bin_tolerance: float, l1_tolerance: float) -> bool:
    if not numeric_vector(key, 101, bin_tolerance):
        return False
    actual = submitted_evidence[key]
    expected = expected_evidence[key]
    return abs(sum(float(x) for x in actual) - 1.0) <= 1e-6 and sum(
        abs(float(a) - e) for a, e in zip(actual, expected)
    ) <= l1_tolerance


def evidence_passes(tier: str) -> bool:
    if tier == "tier1":
        return numeric_vector("tier1_terminal_summary", 7, [0.25, 0.20, 0.80, 0.40, 0.30, 0.50, 1.00])
    if tier == "tier2":
        return (
            numeric_vector("tier2_terminal_summary", 7, [0.25, 0.20, 0.80, 0.40, 0.30, 0.50, 1.00])
            and numeric_vector("tier2_boundary_summary", 7, 1.5)
            and histogram_matches("tier2_stop_time_histogram", 0.012, 0.20)
        )
    return (
        numeric_vector("tier3_terminal_basket_summary", 7, [0.15, 0.10, 0.50, 0.25, 0.20, 0.30, 0.60])
        and numeric_vector("tier3_correlated_normal_means", 5, 0.001)
        and numeric_vector("tier3_correlated_normal_stds", 5, 0.001)
        and numeric_vector("tier3_correlated_normal_correlation", 25, 0.001)
        and histogram_matches("tier3_stop_time_histogram", 0.007, 0.10)
    )


tier_passes = {
    "tier1": report.tier1.passed and evidence_passes("tier1"),
    "tier2": report.tier2.passed and evidence_passes("tier2"),
    "tier3": report.tier3.passed and evidence_passes("tier3"),
}
overall = (
    1.0
    if all(tier_passes.values())
    else 0.5
    if tier_passes["tier1"] and tier_passes["tier2"]
    else 0.0
)

verification = Verification()
for tier, tier_report in (("tier1", report.tier1), ("tier2", report.tier2), ("tier3", report.tier3)):
    reason = tier_report.reason if not tier_report.passed else (
        "tier checks and computation evidence passed" if evidence_passes(tier)
        else "reported outputs passed but computation evidence was missing or incorrect"
    )
    verification.check(tier, CheckResult(float(tier_passes[tier]), reason, tier_report.metrics))
verification.check("overall", CheckResult(overall, "hierarchical tier score gated by computation evidence", report.to_dict()))
verification.stat("results_json_present", report.results_json_present)
verification.stat("boundary_present", report.boundary_present)
verification.write()
