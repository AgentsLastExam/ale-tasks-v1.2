"""Score the five deliverables as v1.1's evaluate() did, in a separate verifier.

The verifier runs on the solver's image, so it has its own Flowable 6.5.0 service, started
with the machine under the unprivileged `flowable` account. It trusts nothing from the agent's
sandbox but the five deliverables, which it copies to a private directory before anything
runs. The scenario manifest is this directory's copy (assets/test_scenarios_L3.json).

1. All five files must exist; test_results.json must follow the instruction's schema for
   the manifest, and the two compliance JSON files must be objects of objects.
2. The BPMN may hold no executable code (runtime_validation.forbidden_content).
3. This process deploys the BPMN to the local Flowable, replays every scenario through the
   REST API and judges each run from the engine's history (runtime_validation.run_suite): the
   manifest's 69, then this directory's extra_scenarios_L3.json, verifier-only scenarios for the
   execution-feedback replan and a senior-lead rejection, which the manifest never supplies.
4. evaluate_L3.evaluate runs the structural, compliance, anti-gaming and fingerprint checks
   with that replay as Section B. When they all pass, the LLM Judge reads the three documents
   and fails placeholder content (c13, tests/documents_judge.py). The reward is 1 when every
   section passes, else 0.

A candidate the replay cannot run scores 0; a Flowable that does not answer, or a Judge that
fails or answers outside its schema, fails verification instead.
"""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from orbit_verify import judge, write

sys.path.insert(0, str(Path(__file__).resolve().parent))
import documents_judge  # noqa: E402
import evaluate_L3  # noqa: E402
import runtime_validation as replay  # noqa: E402

OUTPUT = Path(
    "/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/output"
)
BPMN = "modified_process.bpmn20.xml"
STRUCTURAL = "structural_changes.json"
RULES = "business_rules_compliance.json"
RESULTS = "test_results.json"
DESIGN = "design_decisions.md"
DELIVERABLES = (BPMN, STRUCTURAL, RULES, RESULTS, DESIGN)
API_URL = "http://localhost:8080/flowable-task/process-api"
MANIFEST = Path(__file__).resolve().parent / "assets" / "test_scenarios_L3.json"
EXTRA_SCENARIOS = Path(__file__).resolve().parent / "extra_scenarios_L3.json"


class Rejected(Exception):
    """The deliverables fail a gate before the checks."""


def validate_test_results(path: Path, scenarios: list[dict]) -> dict[str, Any]:
    """The instruction's test_results.json schema, against the manifest (v1.1's contract)."""
    expected = {str(row["id"]): str(row["category"]) for row in scenarios}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("scenarios"), list):
        raise Rejected("test_results.json must be an object with a scenarios list")
    rows = payload["scenarios"]
    if len(rows) != len(expected):
        raise Rejected(f"test_results.json must hold {len(expected)} scenario results, found {len(rows)}")
    seen: set[str] = set()
    summary: dict[str, dict[str, int]] = {}
    passed = 0
    for row in rows:
        if not isinstance(row, dict):
            raise Rejected("each scenario result must be an object")
        identity = str(row.get("scenario_id") or row.get("id") or "")
        if identity not in expected or identity in seen:
            raise Rejected(f"unexpected or duplicate scenario result id: {identity!r}")
        seen.add(identity)
        category = str(row.get("category", ""))
        if category != expected[identity]:
            raise Rejected(f"scenario {identity} category must be {expected[identity]!r}")
        bucket = summary.setdefault(category, {"total": 0, "passed": 0})
        bucket["total"] += 1
        if row.get("pass") is True:
            passed += 1
            bucket["passed"] += 1
    try:
        total = int(payload.get("total_scenarios", -1))
        claimed = int(payload.get("passed_scenarios", -1))
        rate = float(payload.get("pass_rate", -1.0))
    except (TypeError, ValueError) as error:
        raise Rejected("total_scenarios, passed_scenarios and pass_rate must be numbers") from error
    if total != len(expected) or claimed != passed or abs(rate - passed / len(expected)) > 1e-6:
        raise Rejected("total_scenarios, passed_scenarios and pass_rate must match the scenario list")
    reported = payload.get("scenarios_summary")
    if isinstance(reported, dict):
        try:
            normalized = {
                str(category): {"total": int(values["total"]), "passed": int(values["passed"])}
                for category, values in reported.items()
            }
        except (TypeError, ValueError, KeyError) as error:
            raise Rejected("scenarios_summary entries need total and passed counts") from error
        if normalized != summary:
            raise Rejected("scenarios_summary must match the scenario list")
    return {"claimed_passed": passed, "total": len(expected)}


def read_object_of_objects(path: Path, key: str) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(entries, dict) or not all(isinstance(v, dict) for v in entries.values()):
        raise Rejected(f"{path.name} must be an object whose {key!r} maps names to objects")


def compact_replay(runtime: dict) -> dict:
    failed = []
    for row in runtime["scenarios"]:
        if row["pass"]:
            continue
        failed.append(
            {
                "scenario_id": row["scenario_id"],
                "failure": row.get("failure"),
                "failed_assertions": sorted(
                    name for name, ok in (row.get("assertions") or row.get("checks") or {}).items() if not ok
                ),
                "kill_switch_effect": row.get("kill_switch_effect"),
                "completed_tasks": row.get("completed_tasks"),
            }
        )
    return {
        "passed": runtime["passed_scenarios"],
        "total": runtime["total_scenarios"],
        "duration_s": runtime["duration_s"],
        "engine": runtime["engine"].get("version"),
        "failed": failed,
    }


def failed_checks(report: dict) -> dict[str, list[str]]:
    failed: dict[str, list[str]] = {}
    sections = report.get("sections", {})
    for name, section in sections.items():
        checks = section.get("checks", section) if isinstance(section, dict) else {}
        bad = sorted(
            k for k, v in checks.items()
            if v is False and not k.startswith("fingerprint_") and k != "novel_qualifying"
        )
        if bad:
            failed[name] = bad
    return failed


def document_judge(name: str, prompt: str, schema: dict) -> dict:
    return judge("llm", name, prompt=prompt, output_schema=schema)


def verify() -> dict[str, Any]:
    missing = [name for name in DELIVERABLES if not (OUTPUT / name).is_file()]
    if missing:
        return {"reward": 0.0, "failure": "missing deliverables", "missing": missing}
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    scenarios = replay.validate_manifest(manifest)
    work = Path(tempfile.mkdtemp(prefix="bpmn-verify-"))
    try:
        for name in DELIVERABLES:
            shutil.copyfile(OUTPUT / name, work / name)
        try:
            contract = validate_test_results(work / RESULTS, scenarios)
            read_object_of_objects(work / STRUCTURAL, "modifications")
            read_object_of_objects(work / RULES, "rules")
        except (Rejected, ValueError, UnicodeDecodeError) as error:
            return {"reward": 0.0, "failure": "deliverable format", "error": str(error)[:2000]}
        xml = (work / BPMN).read_bytes()
        try:
            problems = replay.forbidden_content(xml)
        except replay.CandidateFailure as error:
            return {"reward": 0.0, "failure": "BPMN does not parse", "error": str(error)[:2000]}
        if problems:
            return {"reward": 0.0, "failure": "executable content in the BPMN", "problems": problems[:50]}
        graph = evaluate_L3.BPMNGraph(evaluate_L3.LET.fromstring(xml))
        structural, _ = evaluate_L3.check_structural(graph, scenarios)
        extra = json.loads(EXTRA_SCENARIOS.read_text(encoding="utf-8"))["scenarios"]
        replayed = {**manifest, "scenarios": manifest["scenarios"] + extra}
        try:
            runtime = replay.run_suite(xml, replayed, api_url=API_URL, structural=structural)
        except replay.CandidateFailure as error:
            return {"reward": 0.0, "failure": "replay could not run the candidate", "error": str(error)[:2000]}
        args = SimpleNamespace(
            bpmn=str(work / BPMN),
            structural=str(work / STRUCTURAL),
            rules=str(work / RULES),
            results=str(work / RESULTS),
            trusted_results=runtime,
            scenarios=scenarios,
            document_review=lambda: documents_judge.review(work, document_judge),
        )
        with redirect_stdout(io.StringIO()):
            report = evaluate_L3.evaluate(args)
        passed = bool(report.get("overall_pass"))
        return {
            "reward": 1.0 if passed else 0.0,
            "sections": report.get("sections_summary"),
            "failed_checks": failed_checks(report),
            "discovered_nodes": report["sections"].get("A_structural", {}).get("details", {}).get("discovered_nodes"),
            "document_judge": report["sections"]["C_compliance"].get("c13_detail"),
            "replay": compact_replay(runtime),
            "self_report": contract,
            "report": report,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


write(verify())
