"""Compare A/B v1.1 scoring with a simulated ALE capture and restore."""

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

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/business_finance/digital_marketing_ab_test_analysis_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/business_finance/digital_marketing_ab_test_analysis_1"
scorer_path = source / "scripts/verify_ab_test_outputs.py"
assert scorer_path.read_bytes() == (task / "verify/verify_ab_test_outputs.py").read_bytes()
required_inputs = {"experiment_results_raw.csv", "historical_metrics.csv"}
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    dest = entry["destination"]
    if dest.startswith(("oracle/assets/", "verify/assets/")) or (
        dest.startswith("image/assets/input/") and Path(dest).name in required_inputs
    ):
        assert hashlib.sha256((task / dest).read_bytes()).hexdigest() == entry["sha256"]

spec = importlib.util.spec_from_file_location("verify_ab_test_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("ab_test_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_run_command", "_parse_json_stdout", "evaluate"}
nodes = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
]
assert {node.name for node in nodes} == names
for node in nodes:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("ab_test_capture_probe")
logger.disabled = True
original = {
    "json": json,
    "logger": logger,
    "shlex": shlex,
    "_read_script": lambda name: (source / "scripts" / name).read_text(),
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}
        self.interface = self

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, content):
        Path(path).write_text(content)

    async def run_command(self, command, *, check=False):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        if check and process.returncode:
            raise RuntimeError("command failed")
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }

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
            actual_path = json.loads(stdout)
            guest_path = "/tmp/" + Path(actual_path).name
            self.stages[guest_path] = actual_path
            stdout = json.dumps(guest_path).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(self.stages.get(source_path, source_path), target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="ab-test-capture-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output, reference = temp / "base", temp / "base/output", temp / "reference"
        shutil.copytree(task / "oracle/assets", output)
        shutil.copytree(task / "verify/assets", reference)
        shutil.copytree(task / "image/assets/input", base / "input")
        mutate(temp, base, output, reference)
        # Shared verification reads the live, solver-writable input. Save it so
        # the local artifact probe models that behavior rather than resetting it.
        live_inputs = temp / "live-inputs"
        if (base / "input").is_dir():
            shutil.copytree(base / "input", live_inputs)
        original["EVAL_TMP_DIR"] = str(temp / "original-eval")
        metadata = {
            "input_dir": str(base / "input"),
            "reference_dir": str(reference),
            "remote_output_dir": str(output),
        }
        sandbox = Sandbox()
        source_score = (await original["evaluate"](SimpleNamespace(metadata=metadata), sandbox))[0]

        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=tuple(manifest["artifact_include_files"]),
            preserve_file_directories=manifest.get("artifact_preserve_file_directories", False),
        )
        shutil.rmtree(base, ignore_errors=True)
        await sink.restore(sandbox)
        # Simulate the live input tree retained by shared verification.
        if live_inputs.is_dir():
            shutil.copytree(live_inputs, base / "input", dirs_exist_ok=True)
        verify.TASK_ROOT, verify.REFERENCE = base, reference
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        verify.main()
        migrated_score = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        print(f"{name}: original={source_score}, restored={migrated_score}", flush=True)
        return source_score == migrated_score == expected_score


def as_directory(parent, name):
    path = parent / name
    path.unlink()
    path.mkdir()


def linked_report(temp, _base, output, _reference):
    target = temp / "linked-report.md"
    (output / "experiment_report.md").rename(target)
    (output / "experiment_report.md").symlink_to(target)
    (output / "unselected").symlink_to("missing")


async def main():
    cases = [
        ("reference output", lambda t, b, o, r: None, 1.0),
        ("missing report", lambda t, b, o, r: (o / "experiment_report.md").unlink(), 0.8),
        (
            "invalid report",
            lambda t, b, o, r: (o / "experiment_report.md").write_text("invalid"),
            0.8,
        ),
        ("missing task root", lambda t, b, o, r: shutil.rmtree(b), 0.0),
        ("missing reference", lambda t, b, o, r: (r / "experiment_report.md").unlink(), 0.0),
        (
            "deleted historical input",
            lambda t, b, o, r: (b / "input/historical_metrics.csv").unlink(),
            0.0,
        ),
        (
            "assignment directory",
            lambda t, b, o, r: as_directory(o, "randomization_assignment.csv"),
            0.0,
        ),
        ("results directory", lambda t, b, o, r: as_directory(o, "experiment_results.tsv"), 0.0),
        ("report directory", lambda t, b, o, r: as_directory(o, "experiment_report.md"), 0.0),
        ("linked report", linked_report, 1.0),
    ]
    results = [await check_case(*case) for case in cases]
    if not all(results):
        raise AssertionError(f"{results.count(False)} A/B comparisons differed")


if __name__ == "__main__":
    asyncio.run(main())
