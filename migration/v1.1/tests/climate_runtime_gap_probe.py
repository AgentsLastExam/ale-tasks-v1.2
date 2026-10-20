"""Compare the pinned v1.1 entrypoint with the separate climate scorer.

Run with numpy 1.26.4 and pandas 2.3.3 installed, and uv on PATH. This uses
synthetic data and an offline, empty uv project, not the full Docker image.
"""

import ast
import asyncio
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

assert np.__version__ == "1.26.4"
assert pd.__version__ == "2.3.3"
repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/physical_sciences/climate_prediction"
source = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
original = subprocess.check_output(
    ["git", "-C", str(source), "show", f"{expected}:tasks/physical_sciences/climate_prediction/main.py"],
    text=True,
)
original_scorer = subprocess.check_output(
    ["git", "-C", str(source), "show", f"{expected}:tasks/physical_sciences/climate_prediction/scripts/verify_climate.py"]
)
assert original_scorer == (task / "verify/verify_climate.py").read_bytes()
entry = next(n for n in ast.parse(original).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate")
entry.decorator_list = []
module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), entry], type_ignores=[])
ast.fix_missing_locations(module)
logger = logging.getLogger("climate-runtime-gap")
logger.disabled = True
namespace = {"json": json, "logger": logger, "_read_script": lambda _: original_scorer.decode()}
exec(compile(module, "v1.1-climate-main.py", "exec"), namespace)


class Session:
    def __init__(self, env):
        self.interface = self
        self.env = env

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, text):
        Path(path).write_text(text)

    async def run_command(self, command, check=False):
        run = subprocess.run(["bash", "-c", command], env=self.env, text=True, capture_output=True, timeout=30)
        return {"return_code": run.returncode, "stdout": run.stdout, "stderr": run.stderr}


def main():
    asset_root = Path(os.environ["ALE_CLIMATE_ASSET_ROOT"])
    with tempfile.TemporaryDirectory(prefix="climate-runtime-gap-") as tmp:
        tmp = Path(tmp)
        base, reference = tmp / "base", tmp / "reference"
        (base / "software").mkdir(parents=True)
        (base / "input/runtime_env").mkdir(parents=True)
        (base / "output/processed").mkdir(parents=True)
        (base / "output/submissions").mkdir()
        (reference / "processed").mkdir(parents=True)
        for name in ("bootstrap_runtime.sh", "python_with_task_deps.sh"):
            shutil.copyfile(asset_root / "software" / name, base / "software" / name)
        runtime = base / "input/runtime_env"
        (runtime / "pyproject.toml").write_text('[project]\nname = "climate-probe"\nversion = "0.0.1"\nrequires-python = ">=3.11"\ndependencies = []\n')
        env = dict(os.environ, UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never", UV_CACHE_DIR=str(tmp / "uv-cache"), UV_PROJECT_ENVIRONMENT=str(tmp / "venv"), UV_PYTHON=sys.executable)
        subprocess.run(["uv", "lock", "--project", str(runtime)], env=env, check=True, capture_output=True, timeout=30)
        good_lock = (runtime / "uv.lock").read_bytes()
        good_project = (runtime / "pyproject.toml").read_bytes()

        shapes = {"train_inputs": [2, 2], "train_outputs": [2, 2, 48, 72], "test_inputs": [2, 2]}
        (base / "input/metadata.json").write_text(json.dumps({"shapes": shapes}))
        processed = base / "output/processed"
        np.save(processed / "train_inputs.npy", np.zeros((2, 2), dtype=np.float32))
        np.save(processed / "train_outputs.npy", np.zeros((2, 2, 48, 72), dtype=np.float32))
        np.save(processed / "test_inputs.npy", np.zeros((2, 2), dtype=np.float32))
        np.save(processed / "test_predictions.npy", np.ones((120, 2, 48, 72), dtype=np.float32))
        (processed / "metadata.json").write_text("{}")
        (base / "output/submissions/kaggle_submission.csv").write_text("ID,Prediction\n")
        np.save(reference / "processed/test_outputs.npy", np.ones((120, 2, 48, 72), dtype=np.float32))
        np.save(reference / "processed/train_outputs.npy", np.zeros((2, 2, 48, 72), dtype=np.float32))
        (reference / "evaluation_contract.json").write_text(json.dumps({"hidden_accuracy_thresholds": {"tas_monthly_rmse_max": 0.1, "tas_mean_map_rmse_max": 0.1, "pr_monthly_rmse_max": 0.1, "pr_mean_map_rmse_max": 0.1}}))
        cfg = SimpleNamespace(metadata={"task_dir": str(base), "input_dir": str(base / "input"), "reference_dir": str(reference), "remote_output_dir": str(base / "output")})
        namespace["EVAL_TMP_DIR"] = str(tmp / "original-verifier")
        score_command = [sys.executable, str(task / "verify/verify_climate.py"), "--output-dir", str(base / "output"), "--reference-dir", str(reference), "--input-dir", str(base / "input")]
        separate = json.loads(subprocess.check_output(score_command, text=True, stderr=subprocess.DEVNULL))["score"]
        wrapper = base / "software/python_with_task_deps.sh"
        wrapper_bytes = wrapper.read_bytes()
        bootstrap = base / "software/bootstrap_runtime.sh"
        bootstrap_bytes = bootstrap.read_bytes()
        for name, change, wanted in (
            ("intact", lambda: None, separate),
            ("missing bootstrap", lambda: bootstrap.unlink(), separate),
            ("missing wrapper", lambda: wrapper.unlink(), 0.0),
            ("failing wrapper", lambda: wrapper.write_text("#!/bin/sh\nexit 1\n"), 0.0),
            ("score-printing wrapper", lambda: wrapper.write_text("#!/bin/sh\nprintf '{\"score\":1.0}\\n'\n"), 1.0),
            ("missing lock", lambda: (runtime / "uv.lock").unlink(), 0.0),
            ("invalid lock", lambda: (runtime / "uv.lock").write_text("not a lock\n"), 0.0),
            (
                "changed project, frozen lock",
                lambda: (runtime / "pyproject.toml").write_text(
                    good_project.decode().replace('dependencies = []', 'dependencies = ["nonexistent-climate-probe-package"]')
                ),
                separate,
            ),
            (
                "custom wrapper ignores missing lock",
                lambda: (
                    (runtime / "uv.lock").unlink(),
                    wrapper.write_text("#!/bin/sh\nprintf '{\"score\":1.0}\\n'\n"),
                ),
                1.0,
            ),
        ):
            wrapper.write_bytes(wrapper_bytes)
            bootstrap.write_bytes(bootstrap_bytes)
            (runtime / "uv.lock").write_bytes(good_lock)
            (runtime / "pyproject.toml").write_bytes(good_project)
            change()
            actual = asyncio.run(namespace["evaluate"](cfg, Session(env)))[0]
            assert actual == wanted, (name, actual, wanted)
            print(f"{name}: original={actual} separate={separate}")


if __name__ == "__main__":
    main()
