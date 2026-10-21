"""Compare OpenROAD early score/error gates with the pinned v1.1 entrypoint.

Sandbox and subprocess substitutes do not test QEMU, the full OpenROAD flow,
reseed scoring, or a positive solution.
"""

import ast
import asyncio
import importlib.util
import json
import logging
import math
import os
import shlex
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import yaml

from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task_name = "engineering/openroad_sky130_ibex_pnr_signoff"
task = repo / "tasks" / task_name
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
source_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == source_commit
)
source = source_repo / "tasks" / task_name / "main.py"
scorer = source.parent / "scripts/verify_submission.py"
assert scorer.read_bytes() == (task / "verify/verify_submission.py").read_bytes()
tree = ast.parse(source.read_text())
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
logger = logging.getLogger("openroad_missing_probe")
logger.disabled = True


async def run_command(session, _command, **_kwargs):
    work = Path(session.scratch) / "source-run"
    work.mkdir()
    return {"return_code": 0, "stdout": str(work)}


async def run_verifier(_session, parts, **_kwargs):
    argv = shlex.split(" ".join(parts))
    argv[0] = "python3"
    process = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
    if process.returncode not in (0, 1):
        raise RuntimeError("verifier exited unexpectedly")
    return stdout.decode(), stderr.decode()


original = {
    "logger": logger,
    "EVAL_TMP_DIR": "/dev/shm",
    "_run_command": run_command,
    "_run_verifier_background": run_verifier,
    "_read_script": lambda _name: scorer.read_text(),
    "_parse_json_stdout": lambda text: json.loads(text.strip().splitlines()[-1]),
    "shlex": shlex,
    "math": math,
}
exec(compile(ast.fix_missing_locations(module), str(source), "exec"), original)
spec = importlib.util.spec_from_file_location("openroad_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
verify.SCORER = task / "verify/verify_submission.py"
real_run = subprocess.run


def local_run(argv, *args, **kwargs):
    if argv[0] == "chown":
        return subprocess.CompletedProcess(argv, 0)
    if argv[:4] == ["runuser", "-u", "user", "--"]:
        argv = argv[4:]
    return real_run(argv, *args, **kwargs)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self, scratch):
        self.scratch = scratch
        self.interface = self

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def create_dir(self, _path):
        pass

    async def write_file(self, path, contents):
        if isinstance(contents, str):
            contents = contents.encode()
        Path(path).write_bytes(contents)

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        source, target = Path(source), Path(target)
        for path in source.rglob("*"):
            if path.is_file():
                destination = target / path.relative_to(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(path.read_bytes())

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


def prepare_reference(reference, reference_kind):
    if reference_kind == "missing":
        return
    reference.mkdir()
    (reference / "frozen_hashes.json").write_text("{}")
    (reference / "reference_metrics.json").write_text("{}")
    starter = reference / "starter_project.zip"
    if reference_kind == "directory-in-place-of-zip":
        starter.mkdir()
    else:
        with zipfile.ZipFile(starter, "w") as archive:
            archive.writestr("starter_project/", "")


async def check_case(name, reference_kind, output_kind, expected):
    with tempfile.TemporaryDirectory(prefix="openroad-missing-", dir="/dev/shm") as directory:
        root = Path(directory)
        reference, output = root / "reference", root / "output"
        prepare_reference(reference, reference_kind)
        if output_kind in {"empty", "partial"}:
            output.mkdir()
            if output_kind == "partial":
                (output / "config.mk").write_text("export OR_SEED=1\n")
        elif output_kind == "file":
            output.write_text("not a directory")
        sandbox = Sandbox(root)
        meta = {
            "variant_name": "base",
            "reference_dir": str(reference),
            "reference_frozen_hashes": str(reference / "frozen_hashes.json"),
            "reference_metrics": str(reference / "reference_metrics.json"),
            "reference_starter_zip": str(reference / "starter_project.zip"),
            "remote_output_dir": str(output),
            "output_dir_name": "output",
        }
        try:
            source_result = (
                "score",
                (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0],
            )
        except Exception as error:
            source_result = ("error", type(error).__name__)
        verify.OUTPUT, verify.REFERENCE = output, reference

        def migrated_result():
            verify.subprocess.run = local_run
            try:
                return ("score", float(verify.evaluate()["normalized_score"]))
            except Exception as error:
                return ("error", type(error).__name__)
            finally:
                verify.subprocess.run = real_run

        live = migrated_result()
        assert source_result == live == expected, (name, source_result, live, expected)
        if not output.exists():
            try:
                await _Artifacts(root / "without-opt-in").collect(sandbox, str(output), "output")
            except ArtifactTransferError:
                pass
            else:
                raise AssertionError("Missing output should fail without the opt-in")
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(root / "run")
        await sink.collect(
            sandbox, str(output), "output", allow_missing=manifest["artifact_allow_missing"]
        )
        if output.is_dir():
            shutil.rmtree(output)
        elif output.exists():
            output.unlink()
        await sink.restore(sandbox)
        restored = migrated_result()
        print(f"{name}: original/live/restored={source_result}/{live}/{restored}", flush=True)
        assert restored == expected, (name, restored, expected)


async def main():
    for case in (
        ("missing output and references", "missing", "missing", ("error", "RuntimeError")),
        ("missing output", "valid", "missing", ("score", 0.0)),
        (
            "missing output and reference zip is a directory",
            "directory-in-place-of-zip",
            "missing",
            ("score", 0.0),
        ),
        ("empty output", "valid", "empty", ("score", 0.0)),
        ("partial output", "valid", "partial", ("score", 0.0)),
        ("output is a file", "valid", "file", ("score", 0.0)),
        ("empty output and missing references", "missing", "empty", ("error", "RuntimeError")),
        (
            "empty output and reference zip is a directory",
            "directory-in-place-of-zip",
            "empty",
            ("error", "RuntimeError"),
        ),
    ):
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
