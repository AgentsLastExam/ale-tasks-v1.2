"""Compare Kubernetes hard-gate scores against the pinned v1.1 entrypoint.

This uses a local Sandbox substitute and does not exercise QEMU, Helm rendering,
Terraform, the live cluster or any positive-scoring submission.
"""

import ast
import asyncio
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

import yaml

from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task_name = "computing_math/k8s_migration_1"
task = repo / "tasks" / task_name
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
source_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == source_commit
)
source = source_repo / "tasks" / task_name / "main.py"
scorer = source.parent / "scripts/verify_k8s_migration.py"
assert scorer.read_bytes() == (task / "verify/verify_k8s_migration.py").read_bytes()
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
logger = logging.getLogger("k8s_migration_missing_probe")
logger.disabled = True


async def run_command(session, command, **_kwargs):
    argv = shlex.split(command)
    argv[0] = sys.executable
    process = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
    session.gate = json.loads(stdout.decode())["hard_gate"]
    return {"return_code": process.returncode, "stdout": stdout.decode(), "stderr": stderr.decode()}


original = {
    "logger": logger,
    "VERIFY_SCRIPT_NAME": "verify_k8s_migration.py",
    "_read_script": lambda _name: scorer.read_text(),
    "_run_command": run_command,
    "shlex": shlex,
    "json": json,
}
exec(compile(ast.fix_missing_locations(module), str(source), "exec"), original)
spec = importlib.util.spec_from_file_location("k8s_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
real_run = subprocess.run


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.interface = self
        self.gate = None

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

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


class Capture:
    score = None

    def check(self, _name, value):
        Capture.score = value

    def aggregate(self, *_args, **_kwargs):
        pass

    def write(self):
        pass


def prepare_output(output, kind):
    if kind == "missing":
        return
    if kind == "file":
        output.write_text("not a directory")
        return
    output.mkdir(parents=True)
    if kind == "empty":
        return
    chart = output / "helm/webapp-chart"
    chart.mkdir(parents=True)
    chart_yaml = chart / "Chart.yaml"
    chart_yaml.write_text("name: [broken" if kind == "invalid" else "name: example\n")
    if kind != "missing-values" and kind != "invalid":
        (chart / "values.yaml").write_text("{}\n")
        (chart / "templates").mkdir()
        (chart / "templates/secret.yaml").write_text("kind: Secret\nstringData:\n  key: value\n")


async def check_case(kind, expected_gate):
    with tempfile.TemporaryDirectory(prefix="k8s-missing-", dir="/dev/shm") as directory:
        root = Path(directory) / "base"
        root.mkdir()
        output = root / "output"
        prepare_output(output, kind)
        sandbox = Sandbox()
        meta = {
            "eval_tmp_dir": str(root / "eval_data/_eval_tmp"),
            "remote_output_dir": str(output),
            "software_entries": {"kubectl": "/unused/kubectl", "terraform": "/unused/terraform"},
        }
        source_score = (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        assert source_score == 0.0 and expected_gate in sandbox.gate, (
            kind,
            source_score,
            sandbox.gate,
        )
        verify.ROOT = root
        verify.Verification = Capture
        verify.CheckResult = lambda score, **_kwargs: score
        gate = None

        def local_run(argv, *args, **kwargs):
            nonlocal gate
            argv = list(argv)
            argv[0] = sys.executable
            kwargs["cwd"] = str(task / "verify")
            result = real_run(argv, *args, **kwargs)
            gate = json.loads(result.stdout)["hard_gate"]
            return result

        def migrated_score():
            verify.subprocess.run = local_run
            Capture.score = None
            try:
                verify.main()
                return Capture.score, gate
            finally:
                verify.subprocess.run = real_run

        live = migrated_score()
        assert live == (source_score, sandbox.gate), (kind, source_score, sandbox.gate, live)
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
        restored = migrated_score()
        print(
            f"{kind}: original/live/restored score={source_score}/{live[0]}/{restored[0]}; "
            f"gate={sandbox.gate}",
            flush=True,
        )
        assert restored == live, (kind, restored, live)


async def main():
    for kind, expected_gate in (
        ("missing", "Chart.yaml missing"),
        ("empty", "Chart.yaml missing"),
        ("file", "Chart.yaml missing"),
        ("invalid", "Chart.yaml invalid YAML"),
        ("missing-values", "values.yaml missing"),
        ("secret", "plaintext secrets"),
    ):
        await check_case(kind, expected_gate)


if __name__ == "__main__":
    asyncio.run(main())
