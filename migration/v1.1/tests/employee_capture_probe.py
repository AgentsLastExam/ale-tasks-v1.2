"""Compare the employee task's original scoring subprocess with ALE."""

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
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/business_finance/internal_employee_agent_instance_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/business_finance/internal_employee_agent_instance_1"
original_scorer = source / "scripts/run_hidden_suite.py"
migrated_scorer = task / "verify/run_hidden_suite.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Employee scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("run_hidden_suite", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location(
    "employee_verify", task / "verify/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_read_script", "_parse_json_stdout", "_run_command", "evaluate"}
functions = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
]
assert {node.name for node in functions} == names
for node in functions:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        )
    ]
    + functions,
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("employee_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "shlex": shlex,
    "SCRIPTS_DIR": source / "scripts",
    "PASS_THRESHOLD": 0.90,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self, executable_dir):
        self.interface = self
        self.executable_dir = executable_dir

    async def exec(self, argv, **kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, content):
        Path(path).write_text(content)

    async def run_command(self, command, **kwargs):
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "PATH": f"{self.executable_dir}:{os.environ['PATH']}"},
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="employee-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        report = output / "results.json"
        report.write_text('{"example": []}')
        reference = temp / "reference"
        reference.mkdir()
        suite = reference / "test_suite.sh"
        suite.write_text(
            "#!/bin/bash\necho 'Total: 10 Passed: 9 Failed: 1 Pass rate: 90%'\n"
        )
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "task_name": "synthetic-0",
                "output_file": str(report),
                "reference_dir": str(reference),
            }
        )
        namespace["REMOTE_EVAL_TMP_DIR"] = str(temp / "original-evaluator")
        executable_dir = temp / "bin"
        executable_dir.mkdir()
        (executable_dir / "python").symlink_to(sys.executable)
        sandbox = Sandbox(executable_dir)
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        captured_root = await sink.collect(
            sandbox, str(base), "base", includes=("output/results.json",)
        )
        captured_report = captured_root / "output/results.json"
        if report.is_file():
            assert captured_report.read_bytes() == report.read_bytes()
        else:
            assert not captured_report.exists()
        assert not (captured_root / "output/unrelated-link").exists()
        old_env = {
            name: os.environ.get(name)
            for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = report
            verify.SUITE = suite
            verify.main()
            migrated = json.loads((temp / "rewards.json").read_text())["rewards"][
                "overall"
            ]
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_score, (name, original, migrated)
        print(f"{name}: original and ALE scores match ({migrated})")


def linked_output(base, output, _reference):
    path = output / "results.json"
    target = base / "saved-results.json"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == [
        "/home/user/internal_employee_agent_instance_1/base"
    ]
    assert manifest["artifact_include_files"] == ["output/results.json"]
    cases = [
        ("pass threshold", lambda b, o, r: None, 1.0),
        (
            "below threshold",
            lambda b, o, r: (r / "test_suite.sh").write_text("echo 'Pass rate: 89%'\n"),
            0.0,
        ),
        (
            "suite failure with passing metrics",
            lambda b, o, r: (r / "test_suite.sh").write_text(
                "echo 'Pass rate: 90%'; exit 1\n"
            ),
            1.0,
        ),
        ("missing results", lambda b, o, r: (o / "results.json").unlink(), 0.0),
        ("invalid results", lambda b, o, r: (o / "results.json").write_text("{"), 0.0),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0),
        (
            "results are a directory",
            lambda b, o, r: (
                (o / "results.json").unlink(),
                (o / "results.json").mkdir(),
            ),
            0.0,
        ),
        ("missing suite", lambda b, o, r: (r / "test_suite.sh").unlink(), 0.0),
        ("missing reference directory", lambda b, o, r: shutil.rmtree(r), 0.0),
        (
            "suite is a directory",
            lambda b, o, r: (
                (r / "test_suite.sh").unlink(),
                (r / "test_suite.sh").mkdir(),
            ),
            0.0,
        ),
        (
            "suite emits invalid UTF-8",
            lambda b, o, r: (r / "test_suite.sh").write_text("printf '\\377'\n"),
            0.0,
        ),
        ("linked output", linked_output, 1.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
