"""Compare v1.1 MARC scoring with selected-file and directory restoration.

Set ALE_V11_SOURCE_REPO to the frozen release checkout and ALE_MARC_ASSET_TASK
to a materialized MARC Task. This uses a local Sandbox substitute, not Docker.
"""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml
from ale.core.sandbox import OperatingSystem
from ale.core.taskspec import ArtifactRegularFiles, TaskManifestV1
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/education_info/marc_remediation_folio_overlay"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
asset_task = Path(os.environ["ALE_MARC_ASSET_TASK"]).resolve(strict=True)
expected_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual_commit = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual_commit != expected_commit:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/education_info/marc_remediation_folio_overlay"
if (source / "scripts/evaluate_submission.py").read_bytes() != (
    task / "verify/evaluate_submission.py"
).read_bytes():
    raise ValueError("MARC launcher differs from the frozen release")

asset_manifest = json.loads((task / "image/asset-sources.json").read_text())
oracle_root = asset_task / "oracle/assets"
oracle_prefix = "input/starter_project/"
expected_oracle = {
    name.removeprefix(oracle_prefix)
    for name in asset_manifest["release_files"]
    if name.startswith(oracle_prefix)
}
actual_oracle = {
    path.relative_to(oracle_root).as_posix() for path in oracle_root.rglob("*") if path.is_file()
}
if actual_oracle != expected_oracle or any(path.is_symlink() for path in oracle_root.rglob("*")):
    raise ValueError("MARC oracle asset inventory differs from the pinned release")
evaluator_root = asset_task / "verify/assets/evaluator"
expected_evaluator = {
    name.removeprefix("evaluator/")
    for name in asset_manifest["reference_files"]
    if name.startswith("evaluator/")
}
actual_evaluator = {
    path.relative_to(evaluator_root).as_posix()
    for path in evaluator_root.rglob("*")
    if path.is_file()
}
if actual_evaluator != expected_evaluator or any(
    path.is_symlink() for path in evaluator_root.rglob("*")
):
    raise ValueError("MARC evaluator inventory differs from the pinned release")
for name, expected in asset_manifest["release_files"].items():
    if name.startswith(oracle_prefix) and name != oracle_prefix + "scripts/remediate_catalog.py":
        path = oracle_root / name.removeprefix(oracle_prefix)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("MARC oracle input differs from the pinned release: " + name)
for name, expected in asset_manifest["reference_files"].items():
    path = asset_task / "verify/assets" / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("MARC evaluator asset differs from the pinned release: " + name)
solution = asset_task / "oracle/assets/scripts/remediate_catalog.py"
if hashlib.sha256(solution.read_bytes()).hexdigest() != asset_manifest["reference_solution_sha256"]:
    raise ValueError("MARC oracle solution differs from the pinned historical solution")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tree = ast.parse((source / "main.py").read_text())
names = {"_run_command", "evaluate"}
functions = [
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name in names
]
if {node.name for node in functions} != names:
    raise ValueError("The frozen evaluator entrypoint changed")
for node in functions:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *functions,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("marc_capture_probe")
logger.disabled = True
namespace = {"json": json, "logger": logger, "TASK_NAME": "marc", "SCRIPTS_DIR": source / "scripts"}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102
verify = load("marc_ale_verify", task / "verify/verify.py")


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self, temporary):
        self.interface = self
        self.temporary = temporary
        self.stages = {}

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def write_file(self, path, data):
        Path(path).write_text(data)

    async def run_command(self, command, **kwargs):
        words = shlex.split(command)
        launcher = next(word for word in words if word.endswith("/evaluate_submission.py"))
        argv = [
            sys.executable,
            launcher,
            "--candidate-dir",
            words[words.index("--candidate-dir") + 1],
            "--evaluator-dir",
            words[words.index("--evaluator-dir") + 1],
        ]
        result = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        return {"return_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}

    async def exec(self, argv, **kwargs):
        staging = len(argv) > 2 and argv[1] == "-c" and "ale-artifact-" in argv[2]
        if staging:
            argv = [*argv]
            argv[2] = argv[2].replace("dir='/tmp'", "dir=" + repr(str(self.temporary)))
        elif argv[0] == "rm" and argv[-1] in self.stages:
            argv = [*argv[:-1], self.stages.pop(argv[-1])]
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        if staging and process.returncode == 0:
            result = json.loads(stdout)
            actual = result["stage"]
            result["stage"] = "/tmp/" + Path(actual).name
            self.stages[result["stage"]] = actual
            stdout = json.dumps(result).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


async def check_case(name, expected):
    with tempfile.TemporaryDirectory(prefix="marc-case-") as directory:
        root = Path(directory)
        base = root / "base"
        output = base / "output"
        submission = output / "submission"
        output.mkdir(parents=True)
        shutil.copytree(asset_task / "oracle/assets", submission)
        evaluator = root / "evaluator"
        shutil.copytree(asset_task / "verify/assets/evaluator", evaluator)
        subprocess.run(
            [
                sys.executable,
                str(submission / "scripts/remediate_catalog.py"),
                "--case-dir",
                str(submission / "input/public_case"),
                "--output-dir",
                str(submission / "outputs/public_case"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=30,
        )
        if name in ("deleted output", "missing both"):
            shutil.rmtree(output)
        if name in ("missing both", "missing evaluator", "file and missing evaluator"):
            shutil.rmtree(evaluator)
        if name == "invalid public output":
            (submission / "outputs/public_case/qa_report.json").write_text("{")
        elif name == "empty submission":
            shutil.rmtree(submission)
            submission.mkdir()
        elif name in ("file submission", "file and missing evaluator", "unreadable file"):
            shutil.rmtree(submission)
            submission.write_text("not a directory")
            if name == "unreadable file":
                submission.chmod(0)
                try:
                    submission.read_bytes()
                except PermissionError:
                    pass
                else:
                    print("unreadable file: skipped (account can read mode 000)")
                    return
        elif name == "unrelated dangling link":
            (output / "unrelated").symlink_to("/missing")
        elif name == "unrelated FIFO":
            os.mkfifo(output / "unrelated")
        elif name == "linked submission directory":
            submission.rename(base / "actual-submission")
            submission.symlink_to("../actual-submission", target_is_directory=True)
        metadata = {
            "candidate_submission_dir": str(submission),
            "evaluator_script": str(evaluator / "evaluate.py"),
            "evaluator_dir": str(evaluator),
            "eval_tmp_dir": str(root / "original-evaluator"),
        }
        sandbox = Sandbox(root)
        try:
            original = (
                "score",
                (await namespace["evaluate"](SimpleNamespace(metadata=metadata), sandbox))[0],
            )
        except RuntimeError:
            original = ("RuntimeError", None)
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        TaskManifestV1.model_validate(manifest)
        sink = _Artifacts(root / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            include_directories=tuple(manifest["artifact_include_directories"]),
            regular_files=tuple(
                ArtifactRegularFiles.model_validate(item)
                for item in manifest["artifact_include_regular_files"]
            ),
        )
        shutil.rmtree(base)
        await sink.restore(sandbox)
        verify.SUBMISSION = submission
        verify.EVALUATOR = evaluator
        original_run = subprocess.run

        def local_python(argv, *args, **kwargs):
            if argv[0] == "/usr/bin/python3.12":
                argv = [sys.executable, *argv[1:]]
            return original_run(argv, *args, **kwargs)

        previous_cwd = Path.cwd()
        old_env = {
            key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(root / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(root / "rewards.json")
            os.chdir(task / "verify")
            try:
                with patch.object(verify.subprocess, "run", side_effect=local_python):
                    verify.main()
                migrated = (
                    "score",
                    json.loads((root / "rewards.json").read_text())["rewards"]["overall"],
                )
            except RuntimeError:
                migrated = ("RuntimeError", None)
        finally:
            os.chdir(previous_cwd)
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected, (name, original, migrated)
        print(f"{name}: original and ALE agree {migrated}")


async def main():
    cases = [
        ("positive", ("score", 1.0)),
        ("invalid public output", ("score", 0.9)),
        ("deleted output", ("score", 0.0)),
        ("missing both", ("score", 0.0)),
        ("missing evaluator", ("RuntimeError", None)),
        ("empty submission", ("score", 0.0)),
        ("file submission", ("score", 0.0)),
        ("file and missing evaluator", ("RuntimeError", None)),
        ("unrelated dangling link", ("score", 1.0)),
        ("unrelated FIFO", ("score", 1.0)),
        ("linked submission directory", ("score", 1.0)),
        ("unreadable file", ("score", 0.0)),
    ]
    for name, expected in cases:
        await check_case(name, expected)


asyncio.run(main())
