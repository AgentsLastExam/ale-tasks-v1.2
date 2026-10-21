"""Check the category BPMN evaluator's missing-output and reference gates.

The local Sandbox substitute does not exercise QEMU or the Flowable suite.
"""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml

from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task_name = "business_finance/bpmn_category_governance_restructuring_l3"
task = repo / "tasks" / task_name
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
source_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip() == source_commit
source = source_repo / "tasks" / task_name / "main.py"
tempfile.tempdir = "/dev/shm"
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
logger = logging.getLogger("bpmn_category_missing_probe")
logger.disabled = True
original = {"logger": logger}
exec(compile(ast.fix_missing_locations(module), str(source), "exec"), original)
spec = importlib.util.spec_from_file_location("category_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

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


async def check_case(name, create_output, create_files, expected):
    with tempfile.TemporaryDirectory(prefix="bpmn-category-") as directory:
        temp = Path(directory)
        output, scenario = temp / "base/output", temp / "missing-scenarios.json"
        if create_output:
            output.mkdir(parents=True)
        files = {
            "output_bpmn": "modified_process.bpmn20.xml",
            "output_structural": "structural_changes.json",
            "output_rules": "business_rules_compliance.json",
            "output_results": "test_results.json",
            "output_design_decisions": "design_decisions.md",
        }
        for filename in list(files.values())[:create_files]:
            (output / filename).write_text("placeholder")
        meta = {key: str(output / filename) for key, filename in files.items()}
        meta["starter_scenarios"] = str(scenario)
        sandbox = Sandbox()
        try:
            source_result = (
                "score",
                (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0],
            )
        except Exception as error:
            source_result = ("error", type(error).__name__)
        verify.OUTPUT, verify.SCENARIOS = output, scenario

        def migrated_result():
            try:
                return ("score", verify.evaluate())
            except Exception as error:
                return ("error", type(error).__name__)

        live = migrated_result()
        assert source_result == live == expected, (name, source_result, live, expected)
        if not output.exists():
            try:
                await _Artifacts(temp / "without-opt-in").collect(sandbox, str(output), "output")
            except ArtifactTransferError:
                pass
            else:
                raise AssertionError("Missing output should fail without the opt-in")
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(output), "output", allow_missing=manifest["artifact_allow_missing"]
        )
        shutil.rmtree(output, ignore_errors=True)
        await sink.restore(sandbox)
        restored = migrated_result()
        print(f"{name}: original/live/restored={source_result}/{live}/{restored}", flush=True)
        assert restored == expected, (name, restored, expected)


async def main():
    for case in (
        ("missing output and reference", False, 0, ("score", 0.0)),
        ("empty output and missing reference", True, 0, ("score", 0.0)),
        ("partial output and missing reference", True, 4, ("score", 0.0)),
        ("complete output and missing reference", True, 5, ("error", "RuntimeError")),
    ):
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
