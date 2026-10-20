"""Compare frozen causal scoring with the ALE verification record."""

import ast
import asyncio
import copy
import importlib.util
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/synthetic_causal_structure_inference"
source = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
prefix = "tasks/computing_math/synthetic_causal_structure_inference"


def source_text(name):
    return subprocess.check_output(["git", "-C", str(source), "show", f"{commit}:{prefix}/{name}"], text=True)


scorer_text = source_text("scripts/score_outputs.py")
assert scorer_text == (task / "verify/score_outputs.py").read_text()
spec = importlib.util.spec_from_file_location("score_outputs", task / "verify/score_outputs.py")
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("causal_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

entry = next(n for n in ast.parse(source_text("main.py")).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate")
entry.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), entry], type_ignores=[])
logger = logging.getLogger("causal_score_probe")
logger.disabled = True
original = {"json": json, "logger": logger, "evaluate_submission_json": scorer.evaluate_submission_json}
exec(compile(ast.fix_missing_locations(module), "v1.1-causal-main.py", "exec"), original)


class Session:
    async def read_file(self, path):
        return Path(path).read_bytes()


def main():
    # A synthetic reference is derived from one row only; no real task data is
    # copied, and the original scorer and ALE verifier use the same reference.
    real = json.loads((task / "verify/assets/gold_standard_submission.json").read_text())
    reference = {"benchmark_name": real["benchmark_name"], "predictions": [real["predictions"][0]]}
    with tempfile.TemporaryDirectory(prefix="causal-score-probe-") as tmp:
        root = Path(tmp)
        output, reference_path = root / "base/output/submission.json", root / "assets/gold_standard_submission.json"
        output.parent.mkdir(parents=True)
        reference_path.parent.mkdir()
        reference_path.write_text(json.dumps(reference))
        cfg = SimpleNamespace(metadata={"output_file": str(output), "reference_file": str(reference_path)})
        verify.ROOT = root / "base"
        os.environ["ALE_VERIFICATION_PATH"] = str(root / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(root / "rewards.json")
        old_cwd = Path.cwd()
        os.chdir(root)
        try:
            cases = [
                ("complete reference fixture", copy.deepcopy(real), 1.0),
                ("correct", copy.deepcopy(reference), 1.0),
                ("empty", {"benchmark_name": reference["benchmark_name"], "predictions": []}, 0.0),
                ("long unknown dataset", {"benchmark_name": reference["benchmark_name"], "predictions": [{"dataset_id": "x" * 70000}]}, 0.0),
                ("many schema errors", {"benchmark_name": reference["benchmark_name"], "predictions": [{} for _ in range(4000)]}, 0.0),
            ]
            for name, payload, expected in cases:
                reference_path.write_text(json.dumps(real if name == "complete reference fixture" else reference))
                output.write_text(json.dumps(payload))
                v11 = asyncio.run(original["evaluate"](cfg, Session()))[0]
                verify.main()
                migrated = json.loads((root / "rewards.json").read_text())["rewards"]["overall"]
                assert v11 == migrated == expected, (name, v11, migrated)
                raw = json.loads((root / "verification.json").read_text())["criteria"][0]["raw_value"]
                if name in {"long unknown dataset", "many schema errors"}:
                    assert raw["diagnostics_truncated"] is True
                    assert raw["schema_error_count"] == (2 if name == "long unknown dataset" else 4001)
                    assert max(map(len, raw["schema_error_sample"])) <= 1024
                else:
                    assert "diagnostics_truncated" not in raw
                print(f"{name}: original={v11}, ALE={migrated}")
        finally:
            os.chdir(old_cwd)


if __name__ == "__main__":
    main()
