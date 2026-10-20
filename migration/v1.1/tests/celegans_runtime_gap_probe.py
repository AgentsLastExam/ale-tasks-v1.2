"""Exercise selected-variant runtime handling using a tiny offline uv project.

Run with the ALE Python environment and ALE_V11_SOURCE_REPO set to a checkout
containing the frozen v1.1 commit. The real uv CLI is used for the source gate;
The HDF5 and scorer scripts are replaced by small successful stubs. This probe
does not validate normal scoring or a complete container episode.
"""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import shlex
import subprocess
import tempfile
import textwrap
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/psychology_neuro/celegans_neuron_tracking"
SOURCE = Path(os.environ["ALE_V11_SOURCE_REPO"])
REVISION = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
source_text = subprocess.check_output(
    ["git", "-C", str(SOURCE), "show", f"{REVISION}:tasks/psychology_neuro/celegans_neuron_tracking/main.py"],
    text=True,
)
names = {"_run_command", "_extract_json_payload", "_uv_runtime_prefix", "_build_contract_check_command", "_build_score_command", "evaluate"}
tree = ast.parse(source_text)
functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
assert {node.name for node in functions} == names
for node in functions:
    node.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), *functions], type_ignores=[])
original = {"json": json, "logging": logging, "logger": logging.getLogger("celegans-probe"), "shlex": shlex, "textwrap": textwrap}
exec(compile(ast.fix_missing_locations(module), "v1.1/main.py", "exec"), original)  # noqa: S102
spec = importlib.util.spec_from_file_location("celegans_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class Session:
    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def run_command(self, command, **_kwargs):
        env = dict(os.environ, UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never")
        result = subprocess.run(  # noqa: ASYNC221 - tiny probe, isolated test subprocess
            command, shell=True, text=True, capture_output=True,
            env=env, timeout=30, check=False,
        )
        return {"return_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


with tempfile.TemporaryDirectory(prefix="celegans-runtime-gap-") as tmp:
    root = Path(tmp)
    runtime = root / "runtime"
    runtime.mkdir()
    project = runtime / "pyproject.toml"
    lock = runtime / "uv.lock"
    project.write_text('[project]\nname = "probe"\nversion = "0.1.0"\n')
    lock.write_text('invalid = [\n')
    input_file, output, gt, scorer, contract = (root / name for name in ("input.h5", "output.h5", "gt.h5", "evaluate.py", "contract.py"))
    for path in (input_file, output, gt):
        path.touch()
    contract.write_text('print(\'{"ok": true}\')\n')
    scorer.write_text('print(\'{"final": 0.72}\')\n')
    meta = {"input_task_file": str(input_file), "output_file": str(output), "reference_scorer": str(scorer), "reference_gt": str(gt), "runtime_pyproject": str(project), "runtime_lock": str(lock), "runtime_env_dir": str(runtime), "eval_scratch_root": str(root / "scratch"), "variant_name": "137", "output_dir_name": "output"}
    assert asyncio.run(original["evaluate"](SimpleNamespace(metadata=meta), Session())) == [0.0]
    values = {"OUTPUT": output, "INPUT": input_file, "RUNTIME_PROJECT": project, "RUNTIME_LOCK": lock, "GT": gt, "SCORER": scorer, "CONTRACT": contract}
    env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"), "ALE_VERDICT_PATH": str(root / "rewards.json"), "UV_OFFLINE": "1", "UV_PYTHON_DOWNLOADS": "never"}
    with patch.multiple(verify, **values), patch.dict(os.environ, env):
        verify.main()
        assert json.loads((root / "rewards.json").read_text())["rewards"]["overall"] == 0.0
        lock.unlink()
        subprocess.run(['uv', 'lock', '--offline', '--project', str(runtime)], env={**os.environ, 'UV_CACHE_DIR': str(root / 'lock-cache')}, check=True, capture_output=True, timeout=30)
        verify.main()
        assert json.loads((root / "rewards.json").read_text())["rewards"]["overall"] == 0.72
    print("invalid lock: original and migrated 0.0; valid tiny project: migrated 0.72")
