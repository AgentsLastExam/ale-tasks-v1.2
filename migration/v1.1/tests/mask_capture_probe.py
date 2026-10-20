"""Compare the v1.1 mask evaluator with ALE's selected-artifact capture."""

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

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/health_medicine/public_health_mask_mandate_ratio"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual_commit = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual_commit != expected_commit:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/health_medicine/public_health_mask_mandate_ratio"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Mask scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("mask_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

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
logger = logging.getLogger("mask_capture_probe")
logger.disabled = True
namespace = {
    "Path": Path,
    "json": json,
    "logger": logger,
    "score_output_bundle": scorer.score_output_bundle,
    "tempfile": tempfile,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)

REFERENCE = {
    "n_pairs": 20,
    "n_unique_counties": 35,
    "ratio_week2": 1.04,
    "ratio_week4": 0.99,
    "ratio_week6": 0.95,
    "ratio_avg_6wk": 1.01,
}


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def linked_output(base, output, _reference):
    saved = base / "saved.json"
    (output / "results.json").rename(saved)
    (output / "results.json").symlink_to(saved)


def unrelated_entries(_base, output, _reference):
    (output / "dangling").symlink_to("missing")
    os.mkfifo(output / "fifo")
    (output / "unselected.bin").write_bytes(b"not scored")


def directory_output(_base, output, _reference):
    (output / "results.json").unlink()
    (output / "results.json").mkdir()


def directory_reference(_base, _output, reference):
    reference.unlink()
    reference.mkdir()


def run_verifier(base, temp):
    old_cwd = Path.cwd()
    old_env = {name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")}
    try:
        os.chdir(temp)
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        verify.OUTPUT = base / "output/results.json"
        try:
            verify.main()
            return ("score", json.loads((temp / "rewards.json").read_text())["rewards"]["overall"])
        except Exception as exc:
            return ("error", type(exc).__name__)
    finally:
        os.chdir(old_cwd)
        for name, value in old_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(prefix="mask-capture-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "assets/reference_output.json"
        reference.parent.mkdir()
        write_json(reference, REFERENCE)
        write_json(output / "results.json", REFERENCE)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_results": str(output / "results.json"),
                "reference_output": str(reference),
            }
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=("output/results.json",),
            omit_unreadable_files=True,
        )
        for unselected in ("dangling", "fifo", "unselected.bin"):
            assert not (sink.root / "base/output" / unselected).exists()
        shared = run_verifier(base, temp)
        await sink.restore(sandbox)
        restored = run_verifier(base, temp)
        assert original == shared == restored == expected_outcome, (
            name,
            original,
            shared,
            restored,
        )
        print(f"{name}: original, shared and restored outcomes match ({original})")


async def check_unreadable_output():
    with tempfile.TemporaryDirectory(prefix="mask-unreadable-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/results.json"
        output.parent.mkdir(parents=True)
        write_json(output, REFERENCE)
        reference = temp / "assets/reference_output.json"
        reference.parent.mkdir()
        write_json(reference, REFERENCE)
        output.chmod(0)
        try:
            try:
                output.read_bytes()
            except PermissionError:
                pass
            else:
                print("unreadable output: skipped because this account can read mode 000 files")
                return
            cfg = SimpleNamespace(
                metadata={"output_results": str(output), "reference_output": str(reference)}
            )
            sandbox = Sandbox()
            assert (await namespace["evaluate"](cfg, sandbox))[0] == 0.0
            sink = _Artifacts(temp / "run")
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=("output/results.json",),
                omit_unreadable_files=True,
            )
            assert sink.entries[0]["unreadable_files"] == ["output/results.json"]
            await sink.restore(sandbox)
            assert not output.exists()
            assert run_verifier(base, temp) == ("score", 0.0)
            print("unreadable output: original and restored verifier both score 0")
        finally:
            if output.exists():
                output.chmod(0o600)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/public_health_mask_mandate_ratio/base"]
    assert manifest["artifact_include_files"] == ["output/results.json"]
    assert manifest["artifact_omit_unreadable_files"] is True
    assert manifest["verify"]["environment_mode"] == "separate"
    cases = [
        ("valid", lambda b, o, r: None, ("score", 1.0)),
        (
            "partial score",
            lambda b, o, r: write_json(o / "results.json", {**REFERENCE, "ratio_week2": 2.0}),
            ("score", 5 / 6),
        ),
        ("missing key", lambda b, o, r: write_json(o / "results.json", {}), ("score", 0.0)),
        ("invalid JSON", lambda b, o, r: (o / "results.json").write_bytes(b"{"), ("score", 0.0)),
        (
            "invalid UTF-8",
            lambda b, o, r: (o / "results.json").write_bytes(b"\xff"),
            ("score", 0.0),
        ),
        (
            "boolean integer",
            lambda b, o, r: write_json(o / "results.json", {**REFERENCE, "n_pairs": True}),
            ("score", 0.0),
        ),
        ("missing output", lambda b, o, r: (o / "results.json").unlink(), ("score", 0.0)),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        ("output is directory", directory_output, ("score", 0.0)),
        ("linked output", linked_output, ("score", 1.0)),
        ("unrelated link and FIFO", unrelated_entries, ("score", 1.0)),
        ("missing reference", lambda b, o, r: r.unlink(), ("score", 0.0)),
        ("invalid reference", lambda b, o, r: r.write_bytes(b"{"), ("score", 0.0)),
        ("reference is directory", directory_reference, ("score", 0.0)),
    ]
    for case in cases:
        await check_case(*case)
    await check_unreadable_output()


asyncio.run(main())
