"""Compare marrow v1.1 grading with separate-verifier artifact capture.

The oracle is reconstructed from a hash-pinned reference and tests scoring;
it is not an independently produced cell-type classification. This local
Sandbox substitute does not replace Docker integration or a fresh agent run.
"""

import ast
import asyncio
import hashlib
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

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/life_sciences/tms_marrow_cell_type_annotation_instance_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
old_task = (
    Path(os.environ["ALE_V11_STAGED_TASKS_REPO"]).resolve(strict=True)
    / "tasks/life_sciences/tms_marrow_cell_type_annotation_instance_1"
)
tempfile.tempdir = "/dev/shm"
source_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == source_commit
)
source = source_repo / "tasks/life_sciences/tms_marrow_cell_type_annotation_instance_1"
assert (source / "eval.py").read_bytes() == (task / "verify/eval.py").read_bytes()
assets = json.loads((task / "image/asset-sources.json").read_text())
entry = next(x for x in assets["assets"] if x["destination"] == "verify/assets/ground_truth.csv")
reference = (old_task / entry["destination"]).read_bytes()
assert hashlib.sha256(reference).hexdigest() == entry["output_sha256"]
header = b"cell_id,cell_type\n"
assert reference.startswith(header)
oracle = b"cell_id,predicted_cell_type\n" + reference[len(header) :]
assert hashlib.sha256(oracle).hexdigest() == assets["oracle_predictions_sha256"]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


scorer = load("eval", task / "verify/eval.py")
verify = load("tms_ale_verify", task / "verify/verify.py")
tree = ast.parse((source / "main.py").read_text())
nodes = [
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
]
assert len(nodes) == 1
nodes[0].decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("tms_capture_probe")
logger.disabled = True
original = {
    "logger": logger,
    "CANONICAL_ALLOWED_LABELS": scorer.CANONICAL_ALLOWED_LABELS,
    "evaluate_prediction_submission": scorer.evaluate_prediction_submission,
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def exec(self, argv, **_kwargs):
        staging = len(argv) > 2 and argv[1] == "-c" and "ale-artifact-" in argv[2]
        if staging:
            argv = [*argv]
            argv[2] = argv[2].replace("dir='/tmp'", "dir='/dev/shm'")
        elif argv[0] == "rm" and argv[-1] in self.stages:
            argv = [*argv[:-1], self.stages.pop(argv[-1])]
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        if staging and process.returncode == 0:
            actual = json.loads(stdout)
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            stdout = json.dumps(guest).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(
            self.stages.get(source_path, source_path), target, dirs_exist_ok=True, symlinks=True
        )

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True, symlinks=True)


async def check_case(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="tms-capture-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/predictions.csv"
        truth = temp / "ground_truth.csv"
        output.parent.mkdir(parents=True)
        output.write_bytes(oracle)
        truth.write_bytes(reference)
        mutate(temp, base, output, truth)
        cfg = SimpleNamespace(
            metadata={
                "predictions_path": str(output),
                "ground_truth_path": str(truth),
                "pass_macro_f1": 0.75,
                "pass_accuracy": 0.85,
            }
        )
        sandbox = Sandbox()
        try:
            source_result = ("score", (await original["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            source_result = ("error", type(exc).__name__)
        verify.OUTPUT, verify.REFERENCE = output, truth
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")

        def migrated_result():
            try:
                verify.main()
                return (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:
                return ("error", type(exc).__name__)

        live = migrated_result()
        if source_result != live or live != expected:
            raise AssertionError(
                f"{name}: original/live/expected={source_result}/{live}/{expected}"
            )
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        root = base if manifest.get("artifact_include_files") else output.parent
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(root),
            "result",
            includes=tuple(manifest.get("artifact_include_files", ())),
            preserve_file_directories=bool(manifest.get("artifact_preserve_file_directories")),
        )
        shutil.rmtree(root, ignore_errors=True)
        await sink.restore(sandbox)
        restored = migrated_result()
        print(f"{name}: original/live/restored={source_result}/{live}/{restored}", flush=True)
        if restored != expected:
            raise AssertionError(f"{name}: captured evidence changed scoring or error behavior")


def unselected_link(temp, _base, output, _truth):
    target = temp / "unselected"
    target.write_text("irrelevant agent file")
    (output.parent / "other-link").symlink_to(target)


def selected_link(temp, _base, output, _truth):
    target = temp / "predictions.csv"
    output.rename(target)
    output.symlink_to(target)


def directory_output(_temp, _base, output, _truth):
    output.unlink()
    output.mkdir()


def incomplete_predictions(_temp, _base, output, _truth):
    rows = output.read_bytes().splitlines(keepends=True)
    output.write_bytes(b"".join(rows[:-1]))


def missing_both(_temp, _base, output, truth):
    output.unlink()
    truth.unlink()


async def main():
    cases = [
        ("unselected symlink", unselected_link, ("score", 1.0)),
        ("reference oracle", lambda *_: None, ("score", 1.0)),
        ("incomplete predictions", incomplete_predictions, ("score", 0.0)),
        ("missing prediction", lambda _t, _b, o, _r: o.unlink(), ("score", 0.0)),
        ("missing output directory", lambda _t, _b, o, _r: shutil.rmtree(o.parent), ("score", 0.0)),
        ("missing task root", lambda _t, b, _o, _r: shutil.rmtree(b), ("score", 0.0)),
        ("selected symlink", selected_link, ("score", 1.0)),
        ("directory prediction", directory_output, ("error", "IsADirectoryError")),
        (
            "invalid UTF-8",
            lambda _t, _b, o, _r: o.write_bytes(b"\xff"),
            ("error", "UnicodeDecodeError"),
        ),
        ("missing reference", lambda _t, _b, _o, r: r.unlink(), ("error", "RuntimeError")),
        ("missing prediction and reference", missing_both, ("score", 0.0)),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
