"""Score the four deliverables in a separate verifier, with v1.1's weights.

v1.1's evaluate() copied the four files out of the agent's VM and ran its static L3 evaluator:
30% structural topology (A), 25% scenario results (B, the agent's own `pass` flags), 15%
compliance (C), 10% each anti-gaming (D), data flow (E) and role coupling (F), each section the
fraction of its checks passed. The weights and check lists are kept; what changed is in
replay.py (B), scoring.py (A, C, D, E, F) and codescan.py, and in task.toml's conversion notes.

The verifier runs on the solver's image, so it has its own Flowable 6.5.0 service. It reads
nothing from the agent's sandbox but the four deliverables, copied to a private directory before
anything runs; the scenario manifest is this directory's copy (assets/test_scenarios_L3.json).

1. All four files must exist (v1.1's gate). test_results.json is the agent's own record and is
   not scored.
2. Gate, reward 0: the BPMN must parse, define process monthlyProductionScheduling_modified_L3,
   hold no executable code (codescan.py) and deploy to Flowable.
3. B is the share of the 63 replayed scenarios whose run meets its assertions (replay.py).
4. A, D, E and F come from scoring.py over the BPMN and the replay; C from the two compliance
   JSON files (read as UTF-8 with or without BOM; a file that does not parse or whose top
   level is not an object satisfies nothing in C).

A Flowable that does not answer fails verification instead of scoring.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codescan  # noqa: E402
import replay  # noqa: E402
import scoring  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base/output")
BPMN = "modified_process.bpmn20.xml"
STRUCTURAL = "structural_changes.json"
RULES = "business_rules_compliance.json"
RESULTS = "test_results.json"
DELIVERABLES = (BPMN, STRUCTURAL, RULES, RESULTS)
API_URL = "http://localhost:8080/flowable-task/process-api"
MANIFEST = Path(__file__).resolve().parent / "assets" / "test_scenarios_L3.json"
WEIGHTS = {"A_structural": 0.30, "B_scenarios": 0.25, "C_compliance": 0.15,
           "D_anti_gaming": 0.10, "E_data_flow": 0.10, "F_role_coupling": 0.10}


def failed(checks: dict) -> list[str]:
    return sorted(k for k, v in checks.items() if v is False)


def compact(runtime: dict) -> dict:
    rows = []
    probes = []
    for row in runtime["scenarios"]:
        for variant in row.get('variants', []):
            if 'probe' in variant:
                probes.append({key: variant[key] for key in ('scenario_id', 'probe', 'pass',
                               'manual_alternative_passed', 'failure') if key in variant} |
                              {'failed_checks': failed(variant.get('checks', {}))})
        if row["pass"]:
            continue
        runs = [row, *(variant for variant in row.get('variants', []) if not variant.get('manual_alternative_passed'))]
        rows.append({
            "scenario_id": row["scenario_id"],
            "failure": [r.get("failure") for r in runs if r.get("failure")] or None,
            "failed_checks": sorted({k for r in runs for k, v in (r.get("checks") or {}).items() if not v}),
            "failed_vetoes": [r["veto"] for r in runs if "veto" in r and not r["pass"]] or None,
            "completed": row.get("completed"),
        })
    return {"passed": runtime["passed"], "total": runtime["total"], "duration_s": runtime["duration_s"],
            "engine": runtime["engine"], "engine_hang": runtime["engine_hang"], "failed": rows,
            'binding': runtime['binding'], 'probes': probes}


def zero(reason: str, **detail) -> dict[str, Any]:
    return {"reward": 0.0, "failure": reason, **detail}


def verify(output: Path = OUTPUT, api_url: str = API_URL) -> dict[str, Any]:
    missing = [name for name in DELIVERABLES if not (output / name).is_file()]
    if missing:
        return zero("missing deliverables", missing=missing)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    scenarios = replay.validate_manifest(manifest)
    work = Path(tempfile.mkdtemp(prefix="bpmn-verify-"))
    try:
        for name in DELIVERABLES:
            shutil.copyfile(output / name, work / name)
        xml = (work / BPMN).read_bytes()
        try:
            problems = codescan.problems(xml)
            root = scoring.parse_xml(xml)
        except (ValueError, scoring.LET.XMLSyntaxError) as error:
            return zero("the BPMN does not parse", error=str(error)[:500])
        if problems:
            return zero("executable content in the BPMN", problems=problems[:50])
        model = scoring.Model(root)
        if model.process_key != scoring.MODIFIED_PROCESS_KEY:
            return zero("wrong process definition key", process_key=model.process_key)
        fields = replay.group_fields(scenarios)
        discovered = scoring.discover(model, fields)
        try:
            runtime = replay.run_suite(xml, manifest, model, api_url=api_url)
        except replay.CandidateFailure as error:
            return zero("Flowable cannot deploy the BPMN", error=str(error)[:2000])
        structural = scoring.check_structural(model, discovered, runtime)
        anti_gaming = scoring.check_anti_gaming(model, discovered, runtime)
        data_flow = scoring.check_data_flow(model, discovered)
        roles = scoring.check_role_coupling(model, discovered)
        compliance = scoring.check_compliance(
            model, discovered, scoring.read_json(work / STRUCTURAL), scoring.read_json(work / RULES))
        sections = {
            "A_structural": scoring.fraction(structural),
            "B_scenarios": runtime["pass_rate"],
            "C_compliance": compliance["score"],
            "D_anti_gaming": scoring.fraction(anti_gaming),
            "E_data_flow": scoring.fraction(data_flow),
            "F_role_coupling": scoring.fraction(roles),
        }
        reward = sum(WEIGHTS[k] * sections[k] for k in WEIGHTS)
        reward = min(1.0, max(0.0, reward)) if math.isfinite(reward) else 0.0
        return {
            "reward": reward,
            'weighted_score_before_rounding': reward,
            'compliance_items_passed': compliance['passed'],
            'scenarios_passed': runtime['passed'],
            **{k.lower(): round(v, 4) for k, v in sections.items()},
            "sections": {k: round(v, 4) for k, v in sections.items()},
            "failed_checks": {
                "A_structural": failed(structural),
                "C_compliance": sorted(
                    [k for k, v in compliance["modifications"].items() if not v]
                    + [k for k, v in compliance["rules"].items() if not v]
                    + [k for k in ("check_30_rule17_structural_match", "check_32_cost_thresholds_consistent",
                                   "check_33_rationale_on_overrides") if not compliance[k]]),
                "D_anti_gaming": failed(anti_gaming),
                "E_data_flow": failed(data_flow),
                "F_role_coupling": failed(roles),
            },
            "replay": compact(runtime),
            "discovered": {k: v for k, v in discovered.items() if v},
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
