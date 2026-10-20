"""Compare original and ALE scoring of a tiny all-unannotated HDF5 output.

ALE_CELEGANS_SCORER must point to the hash-pinned protected scorer;
ALE_SCIENTIFIC_PYTHON must provide h5py and numpy. No recording is copied.
The real scorer and contract script run, but uv and Docker are not exercised.
"""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/psychology_neuro/celegans_neuron_tracking"
SCORER = Path(os.environ["ALE_CELEGANS_SCORER"]).resolve(strict=True)
PYTHON = os.environ["ALE_SCIENTIFIC_PYTHON"]
SOURCE = Path(os.environ["ALE_V11_SOURCE_REPO"])
commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
manifest = json.loads((TASK / "image/asset-sources.json").read_text())
assert hashlib.sha256(SCORER.read_bytes()).hexdigest() == manifest["reference_files"]["evaluate.py"]
text = subprocess.check_output(["git", "-C", str(SOURCE), "show",
    f"{commit}:tasks/psychology_neuro/celegans_neuron_tracking/main.py"], text=True)
names = {"_run_command", "_extract_json_payload", "evaluate"}
functions = [node for node in ast.parse(text).body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
assert {node.name for node in functions} == names
for node in functions:
    node.decorator_list = []
namespace = {"json": json, "logger": logging.getLogger("celegans-empty-probe"),
    "_build_contract_check_command": lambda *_: "contract",
    "_build_score_command": lambda *_: "score"}
module = ast.Module(body=[ast.ImportFrom(module="__future__",
    names=[ast.alias(name="annotations")], level=0), *functions], type_ignores=[])
exec(compile(ast.fix_missing_locations(module), "frozen celegans main.py", "exec"), namespace)
spec = importlib.util.spec_from_file_location("celegans_verify", TASK / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


with tempfile.TemporaryDirectory(prefix="celegans-empty-") as tmp:
    root = Path(tmp)
    src, pred, gt = (root / name for name in ("input.h5", "output.h5", "gt.h5"))
    create = '''import h5py, numpy as np, sys
for path, key, present in [(sys.argv[1], "points", False), (sys.argv[2], "points", False), (sys.argv[3], "points_full", True)]:
    points = np.full((2, 2, 3), np.nan, dtype=np.float32)
    if present: points[:, 1, :] = 1
    with h5py.File(path, "w") as f: f.create_dataset(key, data=points)
'''
    subprocess.run([PYTHON, "-c", create, str(src), str(pred), str(gt)], check=True)
    contract = subprocess.run([PYTHON, str(TASK / "verify/contract_check.py"), str(pred), str(src)],
        capture_output=True, text=True, check=True)
    scored = subprocess.run([PYTHON, str(SCORER), "--pred", str(pred), "--gt", str(gt)],
        capture_output=True, text=True, check=True)
    payload = json.loads(scored.stdout)
    assert json.loads(contract.stdout)["ok"] is True
    assert payload["final"] == 0.0 and payload["stats"]["mean_L1_voxels"] == float("inf")
    project, lock = root / "pyproject.toml", root / "uv.lock"
    project.touch(); lock.touch()
    meta = {"input_task_file": str(src), "output_file": str(pred), "reference_scorer": str(SCORER),
        "reference_gt": str(gt), "runtime_pyproject": str(project), "runtime_lock": str(lock),
        "eval_scratch_root": str(root), "variant_name": "137", "output_dir_name": "output"}

    class Session:
        async def file_exists(self, path): return Path(path).is_file()
        async def directory_exists(self, path): return Path(path).is_dir()
        async def run_command(self, command, **_kwargs):
            result = contract if command == "contract" else scored
            return {"stdout": result.stdout, "stderr": result.stderr, "return_code": result.returncode}

    original = asyncio.run(namespace["evaluate"](SimpleNamespace(metadata=meta), Session()))[0]
    values = {"OUTPUT": pred, "INPUT": src, "RUNTIME_PROJECT": project, "RUNTIME_LOCK": lock,
        "GT": gt, "SCORER": SCORER}
    def run(args, scratch):
        return contract if args[0] == verify.CONTRACT else scored
    env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"),
        "ALE_VERDICT_PATH": str(root / "verdict.json")}
    with patch.multiple(verify, **values), patch.object(verify, "_run_in_runtime", run), patch.dict(os.environ, env):
        verify.main()
    migrated = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
    assert original == migrated == 0.0
    print("Real contract and pinned scorer: mean_L1=Infinity, original=0.0, ALE=0.0")
