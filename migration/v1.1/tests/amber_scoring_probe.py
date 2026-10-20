"""Compare Amber's frozen evaluator with the migrated verifier on local files.

Requires the task's private reference-derived oracle assets. This checks local
scoring and read semantics, not Docker artifact capture or a solved workflow.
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

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = (
    source_repo / "tasks/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1"
)
for filename in ("workflow_checks.py", "workflow_parser.py", "verify_submission.py"):
    migrated = (
        task
        / "verify/tasks/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/scripts"
        / filename
    )
    if (source / "scripts" / filename).read_bytes() != migrated.read_bytes():
        raise ValueError("Amber scorer differs from the frozen release")

sys.path.insert(0, str(task / "verify"))
from tasks.life_sciences.amber_three_stage_mmgbsa_workflow_instance_1.scripts.verify_submission import (
    REQUIRED_FILES,
    evaluate_output_bundle,
)

spec = importlib.util.spec_from_file_location("amber_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
names = {"_run_command", "_read_text_if_exists", "_list_output_files", "evaluate"}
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
logger = logging.getLogger("amber_scoring_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "REQUIRED_OUTPUT_FILES": REQUIRED_FILES,
    "evaluate_output_bundle": evaluate_output_bundle,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102

manifest = json.loads((task / "image/asset-sources.json").read_text())
assets = {
    entry["destination"]: entry.get("output_sha256", entry["sha256"])
    for entry in manifest["assets"]
}
for name in REQUIRED_FILES:
    rel = "oracle/assets/" + name
    if hashlib.sha256((task / rel).read_bytes()).hexdigest() != assets[rel]:
        raise ValueError("Amber oracle asset does not match the pinned release")
reference_asset = task / "verify/assets/FINAL_RESULTS_MMGBSA.dat"
if (
    hashlib.sha256(reference_asset.read_bytes()).hexdigest()
    != assets["verify/assets/FINAL_RESULTS_MMGBSA.dat"]
):
    raise ValueError("Amber verifier asset does not match the pinned release")


class Session:
    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await process.communicate()
        return {"return_code": process.returncode, "stdout": stdout.decode()}


async def run_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(
        prefix="amber-score-probe-", dir="/dev/shm"
    ) as directory:
        temp = Path(directory)
        output = temp / "output"
        output.mkdir()
        for filename in REQUIRED_FILES:
            shutil.copyfile(task / "oracle/assets" / filename, output / filename)
        reference = temp / "reference.dat"
        shutil.copyfile(reference_asset, reference)
        mutate(output, reference)
        cfg = SimpleNamespace(
            metadata={
                "remote_output_dir": str(output),
                "hidden_reference_results": str(reference),
            }
        )
        original = (await namespace["evaluate"](cfg, Session()))[0]
        old_env = {
            key: os.environ.get(key)
            for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.REFERENCE = reference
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
        print(f"{name}: original and migrated score {migrated}")


def link_required(output, _reference):
    existing = output / "submit_min.sh"
    external = output.parent / "saved.sh"
    existing.rename(external)
    existing.symlink_to(external)


def reference_directory(_output, reference):
    reference.unlink()
    reference.mkdir()


def link_output_directory(output, _reference):
    saved = output.parent / "saved-output"
    output.rename(saved)
    output.symlink_to(saved, target_is_directory=True)


async def main():
    cases = [
        ("reference outputs", lambda o, r: None, 1.0),
        ("missing reference", lambda o, r: r.unlink(), 1.0),
        ("empty reference", lambda o, r: r.write_bytes(b""), 1.0),
        ("reference is directory", reference_directory, 1.0),
        ("extra symlink", lambda o, r: (o / "extra").symlink_to(r), 1.0),
        ("required symlink", link_required, 0.0),
        ("output directory symlink", link_output_directory, 0.0),
        ("extra file", lambda o, r: (o / "extra").write_text("x"), 0.0),
        ("ignored gitkeep", lambda o, r: (o / ".gitkeep").touch(), 1.0),
        ("missing script", lambda o, r: (o / "submit_min.sh").unlink(), 0.0),
        (
            "invalid script",
            lambda o, r: (o / "submit_min.sh").write_bytes(b"\xff"),
            0.0,
        ),
    ]
    for case in cases:
        await run_case(*case)


asyncio.run(main())
