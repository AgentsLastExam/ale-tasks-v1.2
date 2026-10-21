"""Compare TP53's v1.1 evaluator with ALE's selected-artifact capture."""

import ast
import asyncio
import hashlib
import html
import importlib.util
import json
import logging
import math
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
task = repo / "tasks/life_sciences/tp53_locus_variant_histone_browser_svg"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual_commit = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual_commit != expected_commit:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/life_sciences/tp53_locus_variant_histone_browser_svg"
original_scorer = source / "scripts/score_svg.py"
migrated_scorer = task / "verify/score_svg.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("TP53 scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_svg", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("tp53_verify", task / "verify/verify.py")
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
logger = logging.getLogger("tp53_capture_probe")
logger.disabled = True
namespace = {"score_svg_bytes": scorer.score_svg_bytes, "logger": logger, "json": json}
exec(compile(module, str(source / "main.py"), "exec"), namespace)

# Build the same private score fixture as the Task materializer without
# downloading its unrelated Chrome and BigWig assets.
materializer = task / "image/materialize_assets.py"
tree = ast.parse(materializer.read_text())
fixture = next(
    node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "make_oracle"
)
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        fixture,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
fixture_namespace = {"Path": Path, "html": html, "json": json, "math": math}
exec(compile(module, str(materializer), "exec"), fixture_namespace)

reference_source = Path(os.environ["ALE_V11_TP53_REFERENCE"]).resolve(strict=True)
manifest = json.loads((task / "image/asset-sources.json").read_text())
reference_entry = next(
    item for item in manifest["assets"] if item["destination"] == "verify/assets/expected_view.json"
)
if hashlib.sha256(reference_source.read_bytes()).hexdigest() != reference_entry["output_sha256"]:
    raise ValueError("TP53 reference does not match the pinned v1.1 asset")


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

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


def linked_output(base, output, _reference):
    saved = base / "saved.svg"
    (output / "output.svg").rename(saved)
    (output / "output.svg").symlink_to(saved)


def unrelated_entries(_base, output, _reference):
    (output / "dangling").symlink_to("missing")
    os.mkfifo(output / "fifo")
    (output / "unselected.bin").write_bytes(b"not scored")


def directory_output(_base, output, _reference):
    (output / "output.svg").unlink()
    (output / "output.svg").mkdir()


def run_verifier(base, temp):
    old_cwd = Path.cwd()
    old_env = {name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")}
    try:
        os.chdir(temp)
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        verify.ROOT = base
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
    with tempfile.TemporaryDirectory(prefix="tp53-capture-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "assets/expected_view.json"
        reference.parent.mkdir()
        shutil.copyfile(reference_source, reference)
        fixture_namespace["make_oracle"](reference, output / "output.svg")
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_svg_path": str(output / "output.svg"),
                "reference_json_path": str(reference),
                "variant_name": "base",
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
            includes=("output/output.svg",),
            omit_unreadable_files=True,
        )
        assert not (sink.root / "base/output/dangling").exists()
        assert not (sink.root / "base/output/fifo").exists()
        assert not (sink.root / "base/output/unselected.bin").exists()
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
    with tempfile.TemporaryDirectory(prefix="tp53-unreadable-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/output.svg"
        output.parent.mkdir(parents=True)
        fixture_namespace["make_oracle"](reference_source, output)
        reference = temp / "assets/expected_view.json"
        reference.parent.mkdir()
        shutil.copyfile(reference_source, reference)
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
                metadata={
                    "output_svg_path": str(output),
                    "reference_json_path": str(reference_source),
                    "variant_name": "base",
                }
            )
            sandbox = Sandbox()
            assert (await namespace["evaluate"](cfg, sandbox))[0] == 0.0
            sink = _Artifacts(temp / "run")
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=("output/output.svg",),
                omit_unreadable_files=True,
            )
            assert sink.entries[0]["unreadable_files"] == ["output/output.svg"]
            await sink.restore(sandbox)
            assert not output.exists()
            assert run_verifier(base, temp) == ("score", 0.0)
            print("unreadable output: original and restored verifier both score 0")
        finally:
            if output.exists():
                output.chmod(0o600)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/tp53_locus_variant_histone_browser_svg/base"]
    assert manifest["artifact_include_files"] == ["output/output.svg"]
    assert manifest["artifact_omit_unreadable_files"] is True
    assert manifest["verify"]["environment_mode"] == "separate"
    cases = [
        ("valid", lambda b, o, r: None, ("score", 1.0)),
        ("missing output file", lambda b, o, r: (o / "output.svg").unlink(), ("score", 0.0)),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        ("empty output", lambda b, o, r: (o / "output.svg").write_bytes(b""), ("score", 0.0)),
        ("malformed SVG", lambda b, o, r: (o / "output.svg").write_bytes(b"<svg"), ("score", 0.1)),
        ("output is directory", directory_output, ("score", 0.0)),
        ("linked output", linked_output, ("score", 1.0)),
        ("unrelated link and FIFO", unrelated_entries, ("score", 1.0)),
        ("missing reference", lambda b, o, r: r.unlink(), ("score", 0.0)),
        ("invalid reference", lambda b, o, r: r.write_bytes(b"{"), ("score", 0.0)),
        ("incomplete reference", lambda b, o, r: r.write_bytes(b"{}"), ("error", "KeyError")),
    ]
    for case in cases:
        await check_case(*case)
    await check_unreadable_output()


asyncio.run(main())
