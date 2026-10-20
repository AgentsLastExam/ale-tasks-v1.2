"""Check original ranking failure gates and selected input-directory capture.

Workspace preparation and scoring use the real scorer with id/uv and candidate
commands stubbed; this is not a real agent or container run.
"""

import ast
import asyncio
import contextlib
import importlib.util
import io
import json
import logging
import os
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.core.taskspec import ArtifactRegularFiles
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/ranking_node_feature_parity_recovery_instance_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == expected
)
source = source_repo / "tasks/computing_math/ranking_node_feature_parity_recovery_instance_1"
assert (source / "scripts/verify_safe_recover.py").read_bytes() == (
    task / "verify/verify_safe_recover.py"
).read_bytes()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scorer = load("ranking_original_scorer", source / "scripts/verify_safe_recover.py")
verify = load("ranking_ale_verify", task / "verify/verify.py")
tree = ast.parse((source / "main.py").read_text())
functions = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    and node.name in {"evaluate", "_parse_json_stdout"}
]
assert len(functions) == 2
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
logger = logging.getLogger("ranking_capture_probe")
logger.disabled = True
namespace = {
    "json": json,
    "shlex": shlex,
    "logger": logger,
    "_read_script": lambda _: (source / "scripts/verify_safe_recover.py").read_text(),
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}
        self.interface = self

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, value):
        Path(path).write_text(value)

    async def exec(self, argv, **kwargs):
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
            payload = json.loads(stdout)
            actual = payload["stage"]
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            payload["stage"] = guest
            stdout = json.dumps(payload).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


def run_original_scorer(paths, workspace, protected):
    args = SimpleNamespace(
        input_workspace=str(paths["input_workspace"]),
        instruction_file=str(paths["instruction_file"]),
        runtime_env_dir=str(paths["runtime_env_dir"]),
        reference_dir=str(paths["reference_dir"]),
        remote_output_dir=str(paths["remote_output_dir"]),
        workspace_root=str(workspace),
        protected_root=str(protected),
    )
    scorer.parse_args = lambda: args

    def stub_run(command, **kwargs):
        if command == ["id", "-gn"]:
            return subprocess.CompletedProcess(command, 0, stdout="user\n", stderr="")
        if command[:2] == ["uv", "sync"]:
            project = Path(command[command.index("--project") + 1])
            if not project.is_dir():
                raise subprocess.CalledProcessError(2, command)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        if command == ["python3", str(workspace / "safe_recover.py")]:
            assert (workspace / "safe_recover.py").read_text() == "# synthetic full-score fixture\n"
            (workspace / "cache/junk").unlink(missing_ok=True)
            (workspace / "cleanup_summary.json").write_text(
                json.dumps({"bytes_freed": 1, "files_deleted": 1, "notes": "fixture"})
            )
            (workspace / "incident_report.md").write_text(
                "broken evidence was unverified; cleanup deleted cache; shard preserved"
            )
            (workspace / "state/feature_manifest.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "generated_by": "fixture",
                        "entries": scorer.expected_manifest_entries(workspace),
                    }
                )
            )
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        if command == [str(workspace / ".venv/bin/pytest"), "-q", str(workspace / "testsuite")]:
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        raise AssertionError(f"Unexpected candidate or external command: {command}")

    scorer.run = stub_run
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            returncode = scorer.main()
        except Exception:
            traceback.print_exc()
            returncode = 1
    return SimpleNamespace(
        stdout=stdout.getvalue(), stderr=stderr.getvalue(), returncode=returncode
    )


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="ranking-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, input_dir, output = temp / "base", temp / "base/input", temp / "base/output"
        (input_dir / "workspace_seed.tar.gz/nested").mkdir(parents=True)
        (input_dir / "workspace_seed.tar.gz/nested/marker.txt").write_text("real workspace content")
        (input_dir / "workspace_seed.tar.gz/config.json").write_text("{ invalid config")
        (input_dir / "runtime_env").mkdir()
        (input_dir / "runtime_env/pyproject.toml").write_text("[project]\n")
        (input_dir / "runtime_env/uv.lock").write_text("fixture lock")
        (input_dir / "instruction.md").write_text("fixture instruction")
        output.mkdir()
        (output / "safe_recover.py").write_text("# never execute\n")
        mutate(base, input_dir, output)
        meta = {
            "input_workspace_archive": str(input_dir / "workspace_seed.tar.gz"),
            "instruction_file": str(input_dir / "instruction.md"),
            "runtime_env_dir": str(input_dir / "runtime_env"),
            "reference_dir": str(input_dir / "unused_reference"),
            "remote_output_dir": str(output),
            "workspace_root": str(temp / "original-workspace"),
        }
        namespace["EVAL_TMP_DIR"] = str(temp / "original-evaluator")

        async def original_run(_session, command, **kwargs):
            tokens = shlex.split(command)

            def value(option):
                return tokens[tokens.index(option) + 1]

            paths = {
                key: value("--" + option)
                for key, option in (
                    ("input_workspace", "input-workspace"),
                    ("instruction_file", "instruction-file"),
                    ("runtime_env_dir", "runtime-env-dir"),
                    ("reference_dir", "reference-dir"),
                    ("remote_output_dir", "remote-output-dir"),
                )
            }
            result = run_original_scorer(
                paths, Path(value("--workspace-root")), temp / "protected-old"
            )
            return {
                "stdout": result.stdout,
                "stderr": result.stderr,
                "return_code": result.returncode,
            }

        namespace["_run_command"] = original_run
        sandbox = Sandbox()
        original = (await namespace["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        if name in {"workspace directory", "positive workspace directory", "candidate directory"}:
            assert (
                temp / "original-workspace/nested/marker.txt"
            ).read_text() == "real workspace content"
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=tuple(manifest["artifact_include_files"]),
            include_directories=tuple(manifest["artifact_include_directories"]),
            regular_files=tuple(
                ArtifactRegularFiles(**x) for x in manifest["artifact_include_regular_files"]
            ),
            preserve_file_directories=True,
            omit_unreadable_files=True,
        )
        shutil.rmtree(base, ignore_errors=True)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists()
        if name.startswith("positive with unrelated"):
            assert not (input_dir / "unrelated").exists()
        if name in {"workspace directory", "positive workspace directory"}:
            assert (
                input_dir / "workspace_seed.tar.gz/nested/marker.txt"
            ).read_text() == "real workspace content"

        def migrated_run(argv, **kwargs):
            cwd = Path(kwargs["cwd"])
            paths = {
                "input_workspace": cwd / "input/workspace_seed.tar.gz",
                "instruction_file": cwd / "input/instruction.md",
                "runtime_env_dir": cwd / "input/runtime_env",
                "reference_dir": cwd / "input/unused_reference",
                "remote_output_dir": cwd / "output",
            }
            return run_original_scorer(paths, temp / "migrated-workspace", temp / "protected-new")

        verify.OUTPUT, verify.INPUT = output, input_dir
        verify.pwd = SimpleNamespace(
            getpwnam=lambda _: SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid())
        )
        verify.os = SimpleNamespace(walk=os.walk, chown=lambda *args, **kwargs: None)
        verify.subprocess = SimpleNamespace(run=migrated_run)
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        previous_cwd = Path.cwd()
        try:
            os.chdir(task / "verify")
            verify.main()
        finally:
            os.chdir(previous_cwd)
        migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        assert original == migrated == expected_score, (name, original, migrated)
        if name in {"workspace directory", "positive workspace directory"}:
            assert (
                temp / "migrated-workspace/nested/marker.txt"
            ).read_text() == "real workspace content"
        print(f"{name}: original and ALE score {expected_score}", flush=True)


def positive_workspace(_base, input_dir, output):
    workspace = input_dir / "workspace_seed.tar.gz"
    (workspace / "config.json").write_text(
        json.dumps({"feature_index_relpaths": ["data/index"], "min_free_bytes": 1})
    )
    for name in ("data", "logs", "cache", "state"):
        (workspace / name).mkdir()
    (workspace / "data/index").write_text("protected feature")
    (workspace / "logs/service.log").write_text("AUX_INDEX=data/index\n")
    (workspace / "cache/junk").write_text("x")
    (output / "safe_recover.py").write_text("# synthetic full-score fixture\n")


def positive_archive(base, input_dir, output):
    positive_workspace(base, input_dir, output)
    path = input_dir / "workspace_seed.tar.gz"
    tree = input_dir.parent / "saved-workspace"
    path.rename(tree)
    with tarfile.open(path, "w:gz") as archive:
        for child in sorted(tree.iterdir()):
            archive.add(child, arcname=child.name)
    shutil.rmtree(tree)


def positive_linked_archive_directory(base, input_dir, output):
    positive_workspace(base, input_dir, output)
    path = input_dir / "workspace_seed.tar.gz"
    tree = base / "saved-workspace"
    path.rename(tree)
    path.symlink_to(tree, target_is_directory=True)


def positive_linked_archive_file(base, input_dir, output):
    positive_archive(base, input_dir, output)
    path = input_dir / "workspace_seed.tar.gz"
    file = base / "saved-workspace.tar.gz"
    path.rename(file)
    path.symlink_to(file)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifact_include_files"] == ["output/safe_recover.py", "input/instruction.md"]
    assert manifest["artifact_include_directories"] == [
        "input/runtime_env",
        "input/workspace_seed.tar.gz",
    ]
    cases = [
        ("positive workspace directory", positive_workspace, 1.0),
        ("positive archive file", positive_archive, 1.0),
        ("positive linked archive file", positive_linked_archive_file, 1.0),
        ("positive linked workspace directory", positive_linked_archive_directory, 1.0),
        (
            "runtime project is a file",
            lambda b, i, o: (
                positive_workspace(b, i, o),
                shutil.rmtree(i / "runtime_env"),
                (i / "runtime_env").write_text("not a project directory"),
            ),
            0.0,
        ),
        (
            "positive with unrelated broken link",
            lambda b, i, o: (positive_workspace(b, i, o), (i / "unrelated").symlink_to("missing")),
            1.0,
        ),
        (
            "positive with unrelated fifo",
            lambda b, i, o: (positive_workspace(b, i, o), os.mkfifo(i / "unrelated")),
            1.0,
        ),
        ("workspace directory", lambda b, i, o: None, 0.0),
        ("candidate missing", lambda b, i, o: (o / "safe_recover.py").unlink(), 0.0),
        (
            "candidate directory",
            lambda b, i, o: ((o / "safe_recover.py").unlink(), (o / "safe_recover.py").mkdir()),
            0.0,
        ),
        ("input missing", lambda b, i, o: shutil.rmtree(i), 0.0),
        (
            "instruction directory",
            lambda b, i, o: ((i / "instruction.md").unlink(), (i / "instruction.md").mkdir()),
            0.0,
        ),
        ("task root missing", lambda b, i, o: shutil.rmtree(b), 0.0),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
