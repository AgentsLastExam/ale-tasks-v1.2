#!/usr/bin/env python3
"""Compare frozen and ALE employee scoring on a recovered VM submission.

Runs the original protected shell suite on a hash-pinned historical output and
small derived inputs. Inputs remain local; temporary files go to scratch. The
session is a local process substitute, not a Docker/VM integration run.
"""

import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/business_finance/internal_employee_agent_instance_1"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True, help="recovered historical results.json")
    parser.add_argument("--suite", type=Path, required=True, help="protected test_suite.sh")
    parser.add_argument("--v11-source", type=Path, required=True, help="frozen v1.1 git checkout")
    parser.add_argument("--scratch-dir", type=Path, help="parent directory for temporary files")
    args = parser.parse_args()
    manifest = json.loads((TASK / "image/asset-sources.json").read_text())
    results, suite = args.results.resolve(strict=True), args.suite.resolve(strict=True)
    expected_suite = next(a["sha256"] for a in manifest["assets"] if a["destination"] == "verify/assets/test_suite.sh")
    for path, expected in ((results, manifest["oracle_telemetry"]["output_sha256"]), (suite, expected_suite)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"hash mismatch: {path.name}")
    original_data = json.loads(results.read_text())
    if len(original_data) != 35 or sum(map(len, original_data.values())) != 54:
        raise ValueError("unexpected historical session/turn counts")
    commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
    prefix = f"{commit}:tasks/business_finance/internal_employee_agent_instance_1/"
    scorer_bytes = subprocess.check_output(["git", "-C", str(args.v11_source), "show", prefix + "scripts/run_hidden_suite.py"])
    if scorer_bytes != (TASK / "verify/run_hidden_suite.py").read_bytes():
        raise AssertionError("frozen and ALE scorer differ")
    source = subprocess.check_output(["git", "-C", str(args.v11_source), "show", prefix + "main.py"], text=True)
    names = {"_parse_json_stdout", "_run_command", "evaluate"}
    functions = [n for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    if {n.name for n in functions} != names:
        raise AssertionError("frozen evaluator functions missing")
    for node in functions:
        node.decorator_list = []
    logger = logging.getLogger("employee-historical-suite-probe")
    logger.disabled = True
    namespace = {"logger": logger, "json": json, "shlex": shlex,
                 "_read_script": lambda name: scorer_bytes.decode(), "PASS_THRESHOLD": 0.90}
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *functions], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "frozen employee main.py", "exec"), namespace)
    scorer = load_module("run_hidden_suite", TASK / "verify/run_hidden_suite.py")
    verify = load_module("employee_verify", TASK / "verify/verify.py")
    metrics_to_compare = ("total", "passed", "failed", "pass_rate", "score", "suite_exit_code")

    with tempfile.TemporaryDirectory(prefix="employee-historical-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        reference = root / "reference"
        reference.mkdir()
        (reference / "test_suite.sh").write_bytes(suite.read_bytes())
        executable = root / "bin"
        executable.mkdir()
        (executable / "python").symlink_to(sys.executable)
        namespace["REMOTE_EVAL_TMP_DIR"] = str(root / "frozen-evaluator")
        class Session:
            interface = None
            def __init__(self):
                self.interface = self
                self.scorer_output = None
            async def file_exists(self, path): return Path(path).is_file()
            async def directory_exists(self, path): return Path(path).is_dir()
            async def create_dir(self, path): Path(path).mkdir(parents=True, exist_ok=True)
            async def write_file(self, path, content): Path(path).write_text(content)
            async def run_command(self, command, **_kwargs):
                env = dict(os.environ, PATH=str(executable) + os.pathsep + os.environ.get("PATH", os.defpath), TMPDIR=str(root))
                proc = await asyncio.create_subprocess_shell(command, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=60)
                self.scorer_output = json.loads(stdout.decode())
                return {"return_code": proc.returncode, "stdout": stdout.decode(), "stderr": stderr.decode()}
        cases = (("historical", results.read_text(), (1.0, 102, 99, 3, 0.97)),
                 ("empty", "{}", (0.0, 102, 36, 66, 0.35)),
                 ("partial", json.dumps(dict(list(original_data.items())[:len(original_data)//2])), (0.0, 102, 71, 31, 0.69)),
                 ("invalid", "{", (0.0, None, None, None, None)))
        outcomes = {}
        for name, content, expected in cases:
            output = root / "results.json"
            output.write_text(content)
            session = Session()
            meta = {"reference_dir": str(reference), "output_file": str(output), "task_name": "employee"}
            original = asyncio.run(namespace["evaluate"](SimpleNamespace(metadata=meta), session))[0]
            observed = {}
            def score_results(*args, **kwargs):
                observed.update(scorer.score_results(*args, **kwargs))
                return observed
            env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"), "ALE_VERDICT_PATH": str(root / "verdict.json"), "TMPDIR": str(root)}
            with patch.multiple(verify, OUTPUT=output, SUITE=reference / "test_suite.sh", score_results=score_results), patch.dict(os.environ, env):
                verify.main()
            migrated = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
            verification = json.loads((root / "verification.json").read_text())
            if original != migrated or migrated != expected[0]:
                raise AssertionError(f"{name}: frozen/ALE score differs")
            for key in metrics_to_compare:
                if session.scorer_output.get(key) != observed.get(key):
                    raise AssertionError(f"{name}: {key} differs")
            for key, value in zip(("total", "passed", "failed", "pass_rate"), expected[1:]):
                if observed.get(key) != value:
                    raise AssertionError(f"{name}: unexpected {key}")
                if value is not None and verification["metrics"][key] != float(value):
                    raise AssertionError(f"{name}: ALE metric {key} differs")
            outcomes[name] = {key: observed[key] for key in metrics_to_compare if key in observed}
        print(json.dumps({"frozen_commit": commit, "scorer_sha256": hashlib.sha256(scorer_bytes).hexdigest(),
                          "historical_output_and_suite_hashes_match_manifest": True,
                          "historical_sessions": 35, "historical_turns": 54,
                          "cases": outcomes, "python": sys.version.split()[0]}, indent=2))


if __name__ == "__main__":
    main()
