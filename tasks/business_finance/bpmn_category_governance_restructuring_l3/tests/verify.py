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
   execution-feedback replan and a senior-lead rejection, plus approval and floor trials.
   Public Booleans must agree; an explicit untested row never replaces an independent check.
4. evaluate_L3.evaluate runs the structural, compliance, anti-gaming and fingerprint checks
   with that replay as Section B. When they all pass, the LLM Judge reads the three documents
   and fails placeholder content (c13, tests/documents_judge.py). Critical failures score
   zero; only localized task-documentation and rule-priority omissions receive deductions.

A candidate the replay cannot run scores 0; a Flowable that does not answer, or a Judge that
fails or answers outside its schema, fails verification instead.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from typing import Any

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
    """Check the public handoff, including explicit untested rows."""
    expected = {str(row["id"]): str(row["category"]) for row in scenarios}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("scenarios"), list):
        raise Rejected("test_results.json must be an object with a scenarios list")
    rows = payload["scenarios"]
    if len(rows) != len(expected):
        raise Rejected(f"test_results.json must hold {len(expected)} scenario results, found {len(rows)}")
    reported = {}
    summary: dict[str, dict[str, int]] = {}
    passed = 0
    for row in rows:
        if not isinstance(row, dict):
            raise Rejected("each scenario result must be an object")
        identity = row.get("scenario_id", row.get("id"))
        if not isinstance(identity, str) or identity not in expected or identity in reported:
            raise Rejected(f"unexpected or duplicate scenario result id: {identity!r}")
        if row.get("id", identity) != identity:
            raise Rejected(f"conflicting scenario IDs for {identity}")
        if "pass" not in row or (row["pass"] is not None and type(row["pass"]) is not bool):
            raise Rejected(f"scenario {identity} must have a Boolean pass or explicit null (not tested)")
        reported[identity] = row["pass"]
        category = str(row.get("category", ""))
        if category != expected[identity]:
            raise Rejected(f"scenario {identity} category must be {expected[identity]!r}")
        bucket = summary.setdefault(category, {"total": 0, "passed": 0})
        bucket["total"] += 1
        if row.get("pass") is True:
            passed += 1
            bucket["passed"] += 1
    total = payload.get("total_scenarios")
    claimed = payload.get("passed_scenarios")
    rate = payload.get("pass_rate")
    if type(total) is not int or total != len(expected) or type(claimed) is not int or claimed != passed:
        raise Rejected("total_scenarios and passed_scenarios must be integer counts matching the rows")
    tested = sum(value is not None for value in reported.values())
    if not tested:
        if "pass_rate" not in payload or rate is not None:
            raise Rejected("pass_rate must be null when all rows are untested")
    elif type(rate) not in (int, float) or not 0 <= rate <= 1 or abs(rate - passed / tested) > 1e-6:
        raise Rejected("pass_rate must be the fraction of tested rows that passed")
    categories = payload.get("scenarios_summary")
    if not isinstance(categories, dict) or categories.keys() != summary.keys():
        raise Rejected("scenarios_summary must cover all manifest categories")
    for category, bucket in summary.items():
        entry = categories[category]
        if not isinstance(entry, dict) or any(type(entry.get(key)) is not int or entry[key] != count
                                              for key, count in bucket.items()):
            raise Rejected(f"scenarios_summary counts do not match {category}")
    if "bpmn_sha256" in payload and str(payload["bpmn_sha256"]).lower() != hashlib.sha256(
        path.with_name(BPMN).read_bytes()
    ).hexdigest():
        raise Rejected("bpmn_sha256 does not match the delivered BPMN")
    return {"claimed_passed": passed, "claimed_tested": tested, "untested": total - tested,
            "total": total, "reported": reported}


def reconcile(contract, runtime):
    actual = {row["scenario_id"]: row["pass"] for row in runtime["scenarios"]}
    return sorted(key for key, passed in contract["reported"].items()
                  if passed is not None and passed != actual[key])


def read_object_of_objects(path: Path, key: str) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(entries, dict) or not all(isinstance(v, dict) for v in entries.values()):
        raise Rejected(f"{path.name} must be an object whose {key!r} maps names to objects")


def compact_replay(runtime: dict) -> dict:
    failed = []
    milestones = {}
    for row in runtime["scenarios"]:
        if "completed_tasks" in row:
            milestones[row["scenario_id"]] = {
                key: row["completed_tasks"].get(task, 0)
                for key, task in (("plans", replay.PLAN), ("chair", replay.CHAIR),
                                  ("senior", replay.SENIOR), ("executions", replay.EXECUTE))
            }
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
        "bpmn_sha256": runtime.get("deployment", {}).get("bpmn_sha256"),
        "milestone_counts": milestones,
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
    from orbit_verify import judge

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
        normal = next(row for row in scenarios if row["id"] == "N01")
        extra.extend(replay.rejection_scenarios(normal, graph) + replay.floor_scenarios(normal))
        replayed = {**manifest, "scenarios": manifest["scenarios"] + extra}
        try:
            runtime = replay.run_suite(xml, replayed, api_url=API_URL, structural=structural)
        except replay.CandidateFailure as error:
            return {"reward": 0.0, "failure": "replay could not run the candidate", "error": str(error)[:2000]}
        contract["mismatches"] = reconcile(contract, runtime)
        runtime["public_report_matches"] = not contract["mismatches"]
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
        return {
            "reward": report["reward"],
            "grading": report.get("grading"),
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


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
