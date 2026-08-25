import json
import re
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

evidence_keys = {
    "tier1": ("tier1_terminal_prices_f8",),
    "tier2": ("tier2_terminal_prices_f8", "tier2_exercise_boundary_f8"),
    "tier3": (
        "tier3_terminal_basket_f8",
        "tier3_correlated_normals_f8",
        "tier3_stop_times_i8",
    ),
}
try:
    submitted_evidence = json.loads((OUTPUT / "computation_evidence.json").read_text())
except (OSError, ValueError):
    submitted_evidence = {}
expected_evidence = json.loads((REFERENCE / "computation_evidence.json").read_text())
digest_pattern = re.compile(r"sha256:[0-9a-f]{64}\Z")


def evidence_passes(tier: str) -> bool:
    return all(
        isinstance(submitted_evidence.get(key), str)
        and digest_pattern.fullmatch(submitted_evidence[key]) is not None
        and submitted_evidence[key] == expected_evidence[key]
        for key in evidence_keys[tier]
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
