#!/usr/bin/env python3
"""Compare frozen and ALE scoring on a recorded C. elegans points dataset.

The input/output HDF5 files are read only for /points and their root/dataset
attributes; only those data are copied to temporary HDF5 files. This test does
not recheck the recording's other datasets or exercise uv, Docker, or a VM.
The caller supplies local protected assets; no task data is stored in the repo.
Run with an interpreter providing ale_verify, plus a scientific Python with
h5py and numpy; see the associated report for an example.
"""

import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import math
import os
import subprocess
import tempfile
import textwrap
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/psychology_neuro/celegans_neuron_tracking"


def equal_values(actual, expected, path):
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            raise AssertionError(f"different keys at {path}")
        for key in expected:
            equal_values(actual[key], expected[key], f"{path}.{key}")
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise AssertionError(f"different list lengths at {path}")
        for index, item in enumerate(expected):
            equal_values(actual[index], item, f"{path}[{index}]")
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-12):
            raise AssertionError(f"different numbers at {path}: {actual} != {expected}")
    elif actual != expected:
        raise AssertionError(f"different values at {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="original input HDF5")
    parser.add_argument("--output", type=Path, required=True, help="recorded agent output HDF5")
    parser.add_argument("--gt", type=Path, required=True, help="hash-pinned 137 ground truth")
    parser.add_argument("--scorer", type=Path, required=True, help="hash-pinned original scorer")
    parser.add_argument("--v11-source", type=Path, required=True, help="frozen v1.1 git checkout")
    parser.add_argument("--scientific-python", type=Path, required=True, help="Python with h5py and numpy")
    parser.add_argument("--recorded-verification", type=Path, help="optional ALE verification JSON to compare")
    parser.add_argument("--scratch-dir", type=Path, help="parent for temporary reduced HDF5 files")
    args = parser.parse_args()
    for name in ("input", "output", "gt", "scorer", "v11_source"):
        setattr(args, name, getattr(args, name).resolve(strict=True))
    # Resolving a venv's python symlink would bypass its site-packages.
    args.scientific_python = args.scientific_python.absolute()
    if not args.scientific_python.is_file():
        raise FileNotFoundError(args.scientific_python)
    if args.recorded_verification:
        args.recorded_verification = args.recorded_verification.resolve(strict=True)

    manifest = json.loads((TASK / "image/asset-sources.json").read_text())
    for file, key in ((args.scorer, "evaluate.py"), (args.gt, "gt/137_gt.h5")):
        if hashlib.sha256(file.read_bytes()).hexdigest() != manifest["reference_files"][key]:
            raise ValueError(f"Reference SHA-256 mismatch: {key}")
    commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
    source = subprocess.check_output(
        ["git", "-C", str(args.v11_source), "show",
         f"{commit}:tasks/psychology_neuro/celegans_neuron_tracking/main.py"], text=True,
    )
    tree = ast.parse(source)
    builder = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                   and node.name == "_build_contract_check_command")
    contract_text = textwrap.dedent(builder.body[0].value.func.value.args[0].value).strip()
    if contract_text != (TASK / "verify/contract_check.py").read_text().strip():
        raise AssertionError("Frozen and ALE contracts differ")
    names = {"_run_command", "_extract_json_payload", "evaluate"}
    functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                 and node.name in names]
    if {node.name for node in functions} != names:
        raise AssertionError("Frozen evaluator functions missing")
    for node in functions:
        node.decorator_list = []
    namespace = {"json": json, "logger": logging.getLogger("celegans-recorded-probe"),
                 "_build_contract_check_command": lambda *_: "contract",
                 "_build_score_command": lambda *_: "score"}
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")],
                                             level=0), *functions], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "frozen celegans main.py", "exec"), namespace)
    spec = importlib.util.spec_from_file_location("celegans_verify", TASK / "verify/verify.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               PYTHONNOUSERSITE="1")
    env.pop("PYTHONPATH", None)

    with tempfile.TemporaryDirectory(prefix="celegans-recorded-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        source_h5, prediction_h5 = root / "input.h5", root / "output.h5"
        extract = '''import h5py, numpy as np, sys
for source, destination in zip(sys.argv[1::2], sys.argv[2::2]):
    with h5py.File(source, "r") as original, h5py.File(destination, "w") as reduced:
        for key, value in original.attrs.items(): reduced.attrs[key] = value
        source_points = original["points"]
        assert source_points.shape == (1326, 31, 3) and source_points.dtype == np.dtype("float32")
        data = source_points[...]
        points = reduced.create_dataset("points", data=data)
        for key, value in source_points.attrs.items(): points.attrs[key] = value
        assert np.array_equal(data, points[...], equal_nan=True)
'''
        subprocess.run([str(args.scientific_python), "-c", extract, str(args.input), str(source_h5),
                        str(args.output), str(prediction_h5)], env=env, check=True, timeout=60)
        commands = {
            "contract": [str(TASK / "verify/contract_check.py"), str(prediction_h5), str(source_h5)],
            "score": [str(args.scorer), "--pred", str(prediction_h5), "--gt", str(args.gt)],
        }
        calls = []
        def run(name):
            calls.append(name)
            result = subprocess.run([str(args.scientific_python), *commands[name]], env=env,
                                    capture_output=True, text=True, timeout=120)
            if result.returncode:
                raise RuntimeError(f"{name} failed with exit code {result.returncode}: {result.stderr[-2000:]}")
            return result

        project, lock = root / "pyproject.toml", root / "uv.lock"
        project.touch(); lock.touch()
        meta = {"input_task_file": str(source_h5), "output_file": str(prediction_h5),
                "reference_scorer": str(args.scorer), "reference_gt": str(args.gt),
                "runtime_pyproject": str(project), "runtime_lock": str(lock),
                "eval_scratch_root": str(root), "variant_name": "137", "output_dir_name": "output"}
        class Session:
            async def file_exists(self, path): return Path(path).is_file()
            async def directory_exists(self, path): return Path(path).is_dir()
            async def run_command(self, command, **_kwargs):
                result = run(command)
                return {"stdout": result.stdout, "stderr": result.stderr, "return_code": result.returncode}

        original = asyncio.run(namespace["evaluate"](SimpleNamespace(metadata=meta), Session()))[0]
        results = {}
        def run_ale(command, _scratch):
            name = "contract" if command[0] == verify.CONTRACT else "score"
            result = run(name)
            results[name] = json.loads(result.stdout)
            return result
        paths = {"OUTPUT": prediction_h5, "INPUT": source_h5, "RUNTIME_PROJECT": project,
                 "RUNTIME_LOCK": lock, "GT": args.gt, "SCORER": args.scorer}
        files = {"ALE_VERIFICATION_PATH": str(root / "verification.json"),
                 "ALE_VERDICT_PATH": str(root / "verdict.json")}
        with patch.multiple(verify, **paths), patch.object(verify, "_run_in_runtime", run_ale), patch.dict(os.environ, files):
            verify.main()
        if calls != ["contract", "score", "contract", "score"]:
            raise AssertionError(f"Unexpected evaluation sequence: {calls}")
        if results["contract"] != {"ok": True, "errors": []}:
            raise AssertionError("Reduced-points contract did not pass")
        score = results["score"]
        migrated = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
        if original != migrated or migrated != score["final"]:
            raise AssertionError("Frozen and ALE scores differ")
        if args.recorded_verification:
            previous = json.loads(args.recorded_verification.read_text())["criteria"][0]["raw_value"]
            for key in ("components", "stats", "final"):
                equal_values(score[key], previous[key], key)
        versions = subprocess.check_output(
            [str(args.scientific_python), "-c", "import sys, numpy, h5py; print(sys.version.split()[0], numpy.__version__, h5py.__version__)"],
            env=env, text=True,
        ).strip().split()
        print(json.dumps({"frozen_source_commit": commit, "frozen_contract_equals_ale": True,
                          "reference_hashes_match_manifest": True, "contract_on_points_only": True,
                          "frozen_score": original, "ale_score": migrated, "components": score["components"],
                          "recorded_components_and_stats_match": bool(args.recorded_verification),
                          "numeric_absolute_tolerance": 1e-12,
                          "scientific_python": versions[0], "numpy": versions[1], "h5py": versions[2]}, indent=2))


if __name__ == "__main__":
    main()
