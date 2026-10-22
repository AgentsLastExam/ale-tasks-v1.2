"""Apply the original v1.1 static BPMN evaluator to the output bundle."""

import tempfile
from pathlib import Path
from shutil import copyfile
from score_output_bundle import score_output_bundle
from ale_verify import write

OUTPUT = Path("/home/user/bpmn_supply_disruption_l3/base/output")
FILES = {
    "bpmn_path": "modified_process.bpmn20.xml",
    "structural_path": "structural_changes.json",
    "rules_path": "business_rules_compliance.json",
    "results_path": "test_results.json",
}


def main() -> None:
    score = 0.0
    if all(((OUTPUT / name).exists() for name in FILES.values())):
        try:
            with tempfile.TemporaryDirectory(prefix="bpmn_supply_disruption_eval_") as directory:
                root = Path(directory)
                for name in FILES.values():
                    copyfile(OUTPUT / name, root / name)
                result = score_output_bundle(**{key: root / name for key, name in FILES.items()})
                score = float(result.get("score", 0.0))
        except Exception:
            score = 0.0
    verification = {}
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
