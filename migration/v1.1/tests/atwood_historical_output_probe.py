#!/usr/bin/env python3
"""Score selected historical Atwood VM outputs with frozen and ALE verifiers.

Recover four files from the VM agent's recorded cat output. Two required files
were not fully captured and are replaced with explicit scorer-compatible
surrogates. This tests the scored content, not the original complete submission.
No VM telemetry or private reference is written into the repository.
"""

import argparse
import ast
import asyncio
import csv
import hashlib
import importlib.util
import io
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/social_sciences/atwood_2022_measles_vaccine_reproduction"
TRAJECTORY_SHA256 = "b101c0416432e3254ed1f60bffff953eeb36795fecb2fcbc8cd1cd94d98f8e3a"


def text_for_command(trajectory, exact_command):
    steps = trajectory["steps"]
    matches = []
    for i, step in enumerate(steps):
        for call in step.get("tool_calls") or []:
            if call.get("arguments", {}).get("command") == exact_command:
                if i + 1 == len(steps):
                    raise ValueError("command has no following observation")
                results = (steps[i + 1].get("observation") or {}).get("results") or []
                matches.extend(r for r in results if r.get("tool_call_id") == call["id"] and not r.get("is_error"))
    if len(matches) != 1:
        raise ValueError(f"expected one successful command observation, got {len(matches)}")
    return "".join(c.get("text", "") for c in matches[0]["content"] if c.get("type") == "text")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trajectory", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True, help="directory with two gold JSON files")
    parser.add_argument("--v11-source", type=Path, required=True)
    parser.add_argument("--scratch-dir", type=Path, help="parent directory for temporary files")
    args = parser.parse_args()
    trajectory_bytes = args.trajectory.read_bytes()
    if hashlib.sha256(trajectory_bytes).hexdigest() != TRAJECTORY_SHA256:
        raise ValueError("historical trajectory SHA-256 mismatch")
    trajectory = json.loads(trajectory_bytes)
    if trajectory["task_path"] != "social_sciences/atwood_2022_measles_vaccine_reproduction" or trajectory["variant_index"] != 0:
        raise ValueError("unexpected trajectory identity")
    if (trajectory["agent"].get("name"), trajectory["agent"].get("model")) != ("codex", "gpt-6-astra"):
        raise ValueError("unexpected historical agent or model")
    if trajectory["final_metrics"]["status"] != "completed" or trajectory["final_metrics"]["reward"] != 1.0:
        raise ValueError("unexpected historical status or score")
    command = "/bin/bash -lc 'cat output/paper_coefficients.json output/code_coefficients.json output/coefficient_matches.csv output/verdict.json'"
    captured = text_for_command(trajectory, command)
    decoder = json.JSONDecoder()
    position = 0
    files = {}
    for name in ("paper_coefficients.json", "code_coefficients.json"):
        if captured[position:position+1] != "{":
            raise ValueError(f"missing {name} JSON")
        _, end = decoder.raw_decode(captured, position)
        if captured[end:end+1] != "\n":
            raise ValueError(f"unexpected {name} boundary")
        files[name] = captured[position:end+1]
        position = end + 1
    end = captured.find("\n{", position)
    if end < 0:
        raise ValueError("missing CSV/verdict boundary")
    files["coefficient_matches.csv"] = captured[position:end+1]
    rows = list(csv.DictReader(io.StringIO(files["coefficient_matches.csv"], newline="")))
    if len(rows) != 6:
        raise ValueError("expected six CSV rows")
    position = end + 1
    _, end = decoder.raw_decode(captured, position)
    if captured[end:] != "\n":
        raise ValueError("unexpected verdict boundary")
    files["verdict.json"] = captured[position:end+1]
    # The following two original files were not printed in full. Their
    # surrogates satisfy the only corresponding scorer checks.
    files["execution_log.txt"] = "Surrogate: original VM execution log was not fully retained.\n"
    files["repair_log.json"] = json.dumps({"task_id": "atwood_2022_table2_vaccination_effect", "repairs": []}) + "\n"

    commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
    frozen_scorer = subprocess.check_output(["git", "-C", str(args.v11_source), "show",
        f"{commit}:tasks/social_sciences/atwood_2022_measles_vaccine_reproduction/scripts/score_outputs.py"])
    migrated_scorer = (TASK / "verify/score_outputs.py").read_bytes()
    if frozen_scorer != migrated_scorer:
        raise AssertionError("frozen and migrated scorer differ")
    source = subprocess.check_output(["git", "-C", str(args.v11_source), "show",
        f"{commit}:tasks/social_sciences/atwood_2022_measles_vaccine_reproduction/main.py"], text=True)
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate")
    node.decorator_list = []
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node], type_ignores=[])
    namespace = {"json": json, "logger": logging.getLogger("atwood-historical-probe"), "SCORE_SCRIPT": frozen_scorer.decode()}
    exec(compile(ast.fix_missing_locations(module), "frozen Atwood main.py", "exec"), namespace)
    scorer_spec = importlib.util.spec_from_file_location("score_outputs", TASK / "verify/score_outputs.py")
    scorer = importlib.util.module_from_spec(scorer_spec)
    sys.modules["score_outputs"] = scorer
    scorer_spec.loader.exec_module(scorer)
    verify_spec = importlib.util.spec_from_file_location("atwood_verify", TASK / "verify/verify.py")
    verify = importlib.util.module_from_spec(verify_spec)
    verify_spec.loader.exec_module(verify)

    with tempfile.TemporaryDirectory(prefix="atwood-historical-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        output = root / "output"
        output.mkdir()
        for name, content in files.items():
            (output / name).write_bytes(content.encode("utf-8"))
        reference = args.reference.resolve(strict=True)
        manifest = json.loads((TASK / "image/asset-sources.json").read_text())
        for name in ("gold_paper_coefficients.json", "gold_verdict.json"):
            actual = hashlib.sha256((reference / name).read_bytes()).hexdigest()
            if actual != manifest["reference_files"][name]:
                raise ValueError(f"reference SHA-256 mismatch: {name}")
        class Session:
            interface = None
            def __init__(self): self.interface = self
            async def file_exists(self, path): return Path(path).is_file()
            async def directory_exists(self, path): return Path(path).is_dir()
            async def create_dir(self, path): Path(path).mkdir(parents=True, exist_ok=True)
            async def write_file(self, path, contents): Path(path).write_text(contents)
            async def run_command(self, command):
                # The VM command invokes `python`; point it at this probe's
                # interpreter rather than assume a host-level `python` alias.
                env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.defpath)
                proc = await asyncio.create_subprocess_shell(command, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
                return {"stdout": stdout.decode(), "stderr": stderr.decode(), "return_code": proc.returncode}
        meta = {"reference_dir": str(reference), "hidden_gold_dir": str(reference),
                "eval_tmp_dir": str(root / "eval"), "remote_output_dir": str(output)}
        original = asyncio.run(namespace["evaluate"](SimpleNamespace(metadata=meta), Session()))[0]
        results = scorer.score(output, reference)
        files_env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"), "ALE_VERDICT_PATH": str(root / "verdict.json")}
        with patch.multiple(verify, OUTPUT=output, REFERENCE=reference), patch.dict(os.environ, files_env):
            verify.main()
        migrated = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
        recorded = json.loads((root / "verification.json").read_text())["criteria"][0]["raw_value"]
        if original != migrated or results != recorded or original != trajectory["final_metrics"]["reward"]:
            raise AssertionError("historical score and evaluator outputs do not agree")
        print(json.dumps({"frozen_commit": commit, "scorer_sha256": hashlib.sha256(frozen_scorer).hexdigest(),
                          "frozen_and_ale_scorer_identical": True, "reference_hashes_match_manifest": True,
                          "historical_vm_score": trajectory["final_metrics"]["reward"], "frozen_score": original,
                          "ale_score": migrated, "recovered_bytes": {k: len(v.encode()) for k, v in files.items() if k not in {"execution_log.txt", "repair_log.json"}},
                          "support_files_are_surrogates": True, "score_details": {k: results[k] for k in ("paper_extraction_accuracy", "code_match_accuracy", "verdict_correct", "expected_matched", "expected_total")}}, indent=2))


if __name__ == "__main__":
    main()
