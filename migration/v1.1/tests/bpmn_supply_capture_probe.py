"""Compare the v1.1 BPMN scorer and ALE's missing-artifact capture.

The positive bundle is the previously staged scoring fixture, not an agent
solution. This local Sandbox substitute approximates QEMU file enumeration;
it does not exercise QEMU integration.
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

from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task_name = "business_finance/bpmn_supply_disruption_l3"
task = repo / "tasks" / task_name
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
old_task = Path(os.environ["ALE_V11_STAGED_TASKS_REPO"]).resolve(strict=True) / "tasks" / task_name
tempfile.tempdir = "/dev/shm"
source_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip() == source_commit
source = source_repo / "tasks" / task_name
for name in ("score_output_bundle.py", "evaluate.py", "evaluate_L2.py", "evaluate_L3.py"):
    assert (source / "scripts" / name).read_bytes() == (task / "verify" / name).read_bytes()

fixture_hashes = {
    "business_rules_compliance.json": (
        "7372f5a1fd92d7c638f4994c07e6b9bbe9d65dc7308600b61cc104cbe3cce227"
    ),
    "modified_process.bpmn20.xml": (
        "584ee7d3b96f65ca94e000e0a5c67b615d3212bd57053018148662d7975d5a2a"
    ),
    "structural_changes.json": "a75d94188088b11d3d02ea4103152af3eb09bb10410dfdb7182953956005d103",
    "test_results.json": "4e16f08dfd03408eea0f92a597ee40402150eb9c6e7dadd2de7d59a362a4b158",
}
fixture = {}
for name, digest in fixture_hashes.items():
    data = (old_task / "oracle/assets" / name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest
    fixture[name] = data


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(task / "verify"))
scorer = load("score_output_bundle", task / "verify/score_output_bundle.py")
verify = load("bpmn_supply_verify", task / "verify/verify.py")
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
logger = logging.getLogger("bpmn_supply_capture_probe")
logger.disabled = True
original = {
    "json": json,
    "logger": logger,
    "Path": Path,
    "tempfile": tempfile,
    "score_output_bundle": scorer.score_output_bundle,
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
        # QEMU guestd lists files via rglob/is_file and transfers their bytes.
        source = Path(self.stages.get(source_path, source_path))
        for path in sorted(source.rglob("*")):
            if path.is_file():
                destination = Path(target) / path.relative_to(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(path.read_bytes())

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True, symlinks=True)


async def check_case(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="bpmn-supply-capture-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        for filename, data in fixture.items():
            (output / filename).write_bytes(data)
        mutate(temp, base, output)
        meta = {
            key: str(output / filename)
            for key, filename in {
                "output_bpmn": "modified_process.bpmn20.xml",
                "output_structural": "structural_changes.json",
                "output_rules": "business_rules_compliance.json",
                "output_results": "test_results.json",
            }.items()
        }
        sandbox = Sandbox()
        source_score = (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        verify.OUTPUT = output
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")

        def migrated_score():
            verify.main()
            return json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]

        live = migrated_score()
        assert source_score == live == expected, (name, source_score, live, expected)
        if not output.exists():
            try:
                await _Artifacts(temp / "without-opt-in").collect(sandbox, str(output), "result")
            except ArtifactTransferError:
                pass
            else:
                raise AssertionError(f"{name}: missing output should fail without the opt-in")
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(output), "result", allow_missing=manifest["artifact_allow_missing"]
        )
        shutil.rmtree(output, ignore_errors=True)
        await sink.restore(sandbox)
        restored = migrated_score()
        print(f"{name}: original/live/restored={source_score}/{live}/{restored}", flush=True)
        assert restored == expected, (name, restored, expected)


def selected_link(temp, _base, output):
    path = output / "test_results.json"
    target = temp / "results.json"
    path.rename(target)
    path.symlink_to(target)


def directory_at_selected(_temp, _base, output):
    path = output / "test_results.json"
    path.unlink()
    path.mkdir()


async def main():
    cases = [
        ("positive fixture", lambda *_: None, 1.0),
        ("unrelated dangling link", lambda _t, _b, o: (o / "unrelated").symlink_to("missing"), 1.0),
        ("selected link", selected_link, 1.0),
        ("missing result", lambda _t, _b, o: (o / "test_results.json").unlink(), 0.0),
        ("missing output directory", lambda _t, _b, o: shutil.rmtree(o), 0.0),
        ("missing task root", lambda _t, b, _o: shutil.rmtree(b), 0.0),
        ("directory at result", directory_at_selected, 0.0),
        (
            "invalid BPMN",
            lambda _t, _b, o: (o / "modified_process.bpmn20.xml").write_text("bad"),
            0.0,
        ),
        ("invalid result", lambda _t, _b, o: (o / "test_results.json").write_bytes(b"\xff"), 0.0),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
