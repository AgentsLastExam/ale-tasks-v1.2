"""Evaluate the candidate with v1.1's evaluator-owned Flowable scenario suite."""

import hashlib
import json
import tempfile
from pathlib import Path
from shutil import copyfile

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/bpmn_category_governance_restructuring_l3/base/output")
SCENARIOS = Path(
    "/home/user/bpmn_category_governance_restructuring_l3/base/"
    "input/starter_project/test_scenarios_L3.json"
)
FILES = {
    "bpmn_path": "modified_process.bpmn20.xml",
    "structural_path": "structural_changes.json",
    "rules_path": "business_rules_compliance.json",
    "results_path": "test_results.json",
}
DESIGN = "design_decisions.md"


def evaluate() -> float:
    if not all((OUTPUT / name).exists() for name in (*FILES.values(), DESIGN)):
        return 0.0
    if not SCENARIOS.is_file():
        raise RuntimeError("evaluator-controlled scenario manifest is missing")
    from legacy.runtime_validation import CandidateFailure, run_suite, validate_manifest
    from legacy.score_output_bundle import score_output_bundle

    with tempfile.TemporaryDirectory(prefix="bpmn_category_governance_eval_") as directory:
        root = Path(directory)
        for name in (*FILES.values(), DESIGN):
            copyfile(OUTPUT / name, root / name)
        scenarios = json.loads(SCENARIOS.read_text(encoding="utf-8"))
        validate_manifest(scenarios)
        xml = (root / FILES["bpmn_path"]).read_bytes()
        try:
            trusted = run_suite(
                xml,
                scenarios,
                api_url="http://localhost:8080/flowable-task/process-api",
            )
        except CandidateFailure as exc:
            trusted = {
                "candidate_failure": str(exc),
                "authority": "evaluator_owned_flowable",
                "bpmn_sha256": hashlib.sha256(xml).hexdigest(),
                "manifest_sha256": hashlib.sha256(
                    json.dumps(scenarios, sort_keys=True).encode()
                ).hexdigest(),
            }
        result = score_output_bundle(
            **{key: root / name for key, name in FILES.items()},
            scenario_path=SCENARIOS.resolve(),
            trusted_runtime=trusted,
        )
        return float(result.get("score", 0.0))


def main() -> None:
    verification = Verification()
    verification.check("v1_1_score", CheckResult(evaluate()))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
