"""Compare v1.1 climate scoring with ALE separate-verifier artifacts."""

import ast
import asyncio
import importlib.util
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
import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

assert np.__version__ == "1.26.4"
assert pd.__version__ == "2.3.3"
repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/physical_sciences/climate_prediction"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/physical_sciences/climate_prediction"
original_scorer = source / "scripts/verify_climate.py"
ale_scorer = task / "verify/verify_climate.py"
assert original_scorer.read_bytes() == ale_scorer.read_bytes()
tree = ast.parse((source / "main.py").read_text())
entry = next(
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
)
entry.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        entry,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("climate_capture_probe")
logger.disabled = True
namespace = {
    "json": json,
    "logger": logger,
    "_read_script": lambda name: (source / "scripts" / name).read_text(),
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)
spec = importlib.util.spec_from_file_location("climate_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.interface = self
        self.stages = {}

    async def exec(self, argv, **kwargs):
        # The real Docker sandbox stages in its own /tmp. The local stand-in
        # uses tmpfs to avoid writing these synthetic fixtures to the SSD.
        staging = len(argv) > 2 and argv[1] == "-c" and "ale-artifact-" in argv[2]
        if staging:
            argv = [*argv]
            argv[2] = argv[2].replace("dir='/tmp'", "dir='/dev/shm'")
        elif argv[0] == "rm" and argv[-1] in self.stages:
            argv = [*argv[:-1], self.stages.pop(argv[-1])]
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
        if staging and process.returncode == 0:
            payload = json.loads(stdout)
            actual = payload["stage"] if isinstance(payload, dict) else payload
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            if isinstance(payload, dict):
                payload["stage"] = guest
            else:
                payload = guest
            stdout = json.dumps(payload).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, contents):
        Path(path).write_text(contents)

    async def run_command(self, command, check=False):
        process = await asyncio.create_subprocess_exec(
            "/bin/bash",
            "-lc",
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }


def prepare(base, reference, csv):
    output = base / "output"
    processed = output / "processed"
    processed.mkdir(parents=True)
    (output / "submissions").mkdir()
    shutil.copyfile(csv, output / "submissions/kaggle_submission.csv")
    (base / "input").mkdir()
    (base / "software").mkdir()
    (base / "software/bootstrap_runtime.sh").write_text("#!/bin/sh\nexit 0\n")
    (base / "software/python_with_task_deps.sh").write_text(
        '#!/bin/sh\nexec "' + sys.executable + '" "$@"\n'
    )
    (base / "input/metadata.json").write_text(
        json.dumps(
            {
                "shapes": {
                    "train_inputs": [2, 2],
                    "train_outputs": [2, 2, 48, 72],
                    "test_inputs": [2, 2],
                }
            }
        )
    )
    (processed / "metadata.json").write_text("{}")
    np.save(processed / "train_inputs.npy", np.zeros((2, 2), dtype=np.float32))
    np.save(processed / "train_outputs.npy", np.zeros((2, 2, 48, 72), dtype=np.float32))
    np.save(processed / "test_inputs.npy", np.zeros((2, 2), dtype=np.float32))
    np.save(processed / "test_predictions.npy", np.ones((120, 2, 48, 72), dtype=np.float32))
    (reference / "processed").mkdir(parents=True)
    np.save(reference / "processed/test_outputs.npy", np.ones((120, 2, 48, 72), dtype=np.float32))
    np.save(reference / "processed/train_outputs.npy", np.zeros((2, 2, 48, 72), dtype=np.float32))
    (reference / "evaluation_contract.json").write_text(
        json.dumps(
            {
                "hidden_accuracy_thresholds": {
                    "tas_monthly_rmse_max": 0.1,
                    "tas_mean_map_rmse_max": 0.1,
                    "pr_monthly_rmse_max": 0.1,
                    "pr_mean_map_rmse_max": 0.1,
                }
            }
        )
    )
    return output


async def check_case(name, mutate, expected_score, csv, includes):
    with tempfile.TemporaryDirectory(prefix="climate-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, reference = temp / "base", temp / "reference"
        output = prepare(base, reference, csv)
        mutate(temp, base, output, reference)
        namespace["EVAL_TMP_DIR"] = str(temp / "original-verifier")
        cfg = SimpleNamespace(
            metadata={
                "task_dir": str(base),
                "input_dir": str(base / "input"),
                "reference_dir": str(reference),
                "remote_output_dir": str(output),
            }
        )
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]

        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=includes, preserve_file_directories=True
        )
        shutil.rmtree(base, ignore_errors=True)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists()
        assert not (base / "output/unrelated-link").exists()
        assert not (base / "output/unrelated.bin").exists()

        result = subprocess.run(
            [
                sys.executable,
                str(ale_scorer),
                "--output-dir",
                str(output),
                "--reference-dir",
                str(reference),
                "--input-dir",
                str(base / "input"),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        old_run = verify.subprocess.run
        old_env = {
            key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            verify.subprocess.run = lambda *args, **kwargs: result
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.main()
            migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        finally:
            verify.subprocess.run = old_run
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_score, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})", flush=True)


def partial(_temp, _base, output, _reference):
    np.save(
        output / "processed/test_predictions.npy", np.full((120, 2, 48, 72), 0.5, dtype=np.float32)
    )


def nan_prediction(_temp, _base, output, _reference):
    np.save(
        output / "processed/test_predictions.npy", np.full((120, 2, 48, 72), np.nan, dtype=np.float32)
    )


def directory_metadata(_temp, _base, output, _reference):
    path = output / "processed/metadata.json"
    path.unlink()
    path.mkdir()
    (path / "unselected").write_text("not needed")


def directory_csv(_temp, _base, output, _reference):
    path = output / "submissions/kaggle_submission.csv"
    path.unlink()
    path.mkdir()


def linked_output(temp, _base, output, _reference):
    prediction = output / "processed/test_predictions.npy"
    target = temp / "linked-prediction.npy"
    prediction.rename(target)
    prediction.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


def unrelated_output(_temp, _base, output, _reference):
    with (output / "unrelated.bin").open("wb") as stream:
        stream.truncate(16 * 1024 * 1024)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/climate_prediction/base"]
    assert manifest["artifact_preserve_file_directories"] is True
    includes = tuple(manifest["artifact_include_files"])
    with tempfile.TemporaryDirectory(prefix="climate-fixture-", dir="/dev/shm") as directory:
        csv = Path(directory) / "submission.csv"
        with csv.open("wb") as stream:
            stream.write(b"ID,Prediction\n")
            stream.write(b"0,1\n" * 829440)
        cases = [
            ("perfect prediction", lambda t, b, o, r: None, 1.0),
            ("partial prediction", partial, 0.325),
            ("non-finite prediction metrics", nan_prediction, 0.60),
            ("metadata is directory", directory_metadata, 1.0),
            ("submission is directory", directory_csv, 0.95),
            ("linked prediction and unrelated link", linked_output, 1.0),
            ("unrelated large output", unrelated_output, 1.0),
            ("missing output", lambda t, b, o, r: shutil.rmtree(o), 0.0),
            ("missing task root", lambda t, b, o, r: shutil.rmtree(b), 0.0),
            (
                "missing input metadata",
                lambda t, b, o, r: (b / "input/metadata.json").unlink(),
                0.0,
            ),
            (
                "invalid prediction",
                lambda t, b, o, r: (o / "processed/test_predictions.npy").write_bytes(b"bad"),
                0.0,
            ),
            ("missing reference", lambda t, b, o, r: shutil.rmtree(r), 0.0),
        ]
        for case in cases:
            await check_case(*case, csv, includes)


asyncio.run(main())
