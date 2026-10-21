"""Compare SAP's frozen evaluator with ALE's separate-verifier capture."""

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
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.core.taskspec import ArtifactRegularFiles
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/health_medicine/healthcare_sap_group_sequential_nsclc"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/health_medicine/healthcare_sap_group_sequential_nsclc"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("SAP scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("sap_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_remote_join", "_shell_quote", "_read_bytes_with_retry", "_output_files", "evaluate"}
definitions = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
]
if {node.name for node in definitions} != names:
    raise ValueError("Missing original evaluator functions")
for node in definitions:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *definitions,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("sap_capture_probe")
logger.disabled = True


async def instant_sleep(_delay):
    pass


namespace = {
    "PurePosixPath": PurePosixPath,
    "shlex": shlex,
    "asyncio": SimpleNamespace(sleep=instant_sleep),
    "json": json,
    "logger": logger,
    "evaluate_output_bundle": scorer.evaluate_output_bundle,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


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

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def read_bytes(self, path):
        return Path(path).read_bytes()


def linked_required_file(base, output, _reference):
    target = base / "saved-analysis.R"
    (output / "analysis.R").rename(target)
    (output / "analysis.R").symlink_to(target)


def linked_output_directory(base, output, _reference):
    target = base / "saved-output"
    output.rename(target)
    output.symlink_to(target, target_is_directory=True)


def unscored_tree_and_links(_base, output, _reference):
    (output / "nested").mkdir()
    (output / "nested/cache.bin").write_bytes(b"x" * 512 * 1024)
    (output / "dangling").symlink_to("missing")
    os.mkfifo(output / "fifo")


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(prefix="sap-capture-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        reference = temp / "reference_values.json"
        shutil.copytree(task / "oracle/assets", output)
        shutil.copyfile(task / "verify/assets/reference_values.json", reference)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={"remote_output_dir": str(output), "reference_values_file": str(reference)}
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", regular_files=(ArtifactRegularFiles(path="output"),)
        )
        assert not (sink.root / "base/output/nested").exists()
        assert not (sink.root / "base/output/dangling").is_symlink()
        assert not (sink.root / "base/output/fifo").exists()
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "stale.txt").exists()
        old_env = {
            key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.REFERENCE = reference
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:
                migrated = ("error", type(exc).__name__)
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_outcome, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/healthcare_sap_group_sequential_nsclc/base"]
    assert manifest["artifact_include_regular_files"] == [{"path": "output"}]
    assert manifest["verify"]["environment_mode"] == "separate"
    cases = [
        ("valid", lambda b, o, r: None, ("score", 1.0)),
        (
            "invalid sample size",
            lambda b, o, r: (o / "sample_size.json").write_text("{}"),
            ("score", 0.8),
        ),
        ("missing required output", lambda b, o, r: (o / "analysis.R").unlink(), ("score", 0.0)),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        ("linked required file", linked_required_file, ("score", 0.0)),
        ("linked output directory", linked_output_directory, ("score", 0.0)),
        ("unscored directory, dangling link and FIFO", unscored_tree_and_links, ("score", 1.0)),
        (
            "newline in unrelated filename",
            lambda b, o, r: (o / "junk\nmissing").write_text("unused"),
            ("score", 0.0),
        ),
        (
            "spaces in unrelated filename",
            lambda b, o, r: (o / " padded ").write_text("unused"),
            ("score", 0.0),
        ),
        (
            "spaces around an existing name",
            lambda b, o, r: (o / " SAP.md ").write_text("unused"),
            ("score", 1.0),
        ),
        ("missing reference", lambda b, o, r: r.unlink(), ("score", 0.0)),
        ("invalid reference", lambda b, o, r: r.write_text("bad"), ("error", "JSONDecodeError")),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
