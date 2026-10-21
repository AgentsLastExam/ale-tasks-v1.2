"""Compare missing Amber output through release and ALE artifact handling.

This uses reference-derived release fixtures and a local sandbox substitute;
it does not run Docker, AmberTools, or an agent.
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
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts


TASK = Path(__file__).resolve().parents[2]
VERIFY = TASK / "verify"
SOURCE_COMMIT = "c53bb8d57a8cb456db207377a9901bcefb364ec1"


def load_entrypoints():
    checkout = os.environ.get("ALE_V11_SOURCE_REPO")
    if not checkout:
        pytest.skip("set ALE_V11_SOURCE_REPO to the frozen v1.1 checkout")
    actual = subprocess.check_output(
        ["git", "-C", checkout, "rev-parse", "HEAD"], text=True
    ).strip()
    assert actual == SOURCE_COMMIT
    source = Path(checkout) / "tasks/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1"
    migrated_scripts = VERIFY / "tasks/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/scripts"
    for name in ("workflow_checks.py", "workflow_parser.py", "verify_submission.py"):
        assert (source / "scripts" / name).read_bytes() == (migrated_scripts / name).read_bytes()
    sys.path.insert(0, str(VERIFY))
    from tasks.life_sciences.amber_three_stage_mmgbsa_workflow_instance_1.scripts.verify_submission import (
        REQUIRED_FILES, evaluate_output_bundle,
    )
    spec = importlib.util.spec_from_file_location("amber_verify", VERIFY / "verify.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    names = {"_run_command", "_read_text_if_exists", "_list_output_files", "evaluate"}
    tree = ast.parse((source / "main.py").read_text())
    functions = [node for node in tree.body
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    assert {node.name for node in functions} == names
    for node in functions:
        node.decorator_list = []
    module = ast.fix_missing_locations(ast.Module(body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *functions,
    ], type_ignores=[]))
    logger = logging.getLogger(__name__)
    logger.disabled = True
    namespace = {"logger": logger, "REQUIRED_OUTPUT_FILES": REQUIRED_FILES,
                 "evaluate_output_bundle": evaluate_output_bundle}
    exec(compile(module, str(source / "main.py"), "exec"), namespace)
    return namespace, verify, REQUIRED_FILES


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), 30)
        return {"return_code": process.returncode, "stdout": stdout.decode()}

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), 30)
        return SimpleNamespace(ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode())

    async def download_dir(self, source, destination):
        shutil.copytree(source, destination, dirs_exist_ok=True)

    async def upload_dir(self, source, destination):
        shutil.copytree(source, destination, dirs_exist_ok=True)


@pytest.mark.parametrize("case,expected", [
    ("missing_output", 0.0), ("empty_output", 0.0),
    ("partial_output", 0.0), ("reference_outputs", 1.0),
])
def test_scores_match_after_capture(tmp_path, monkeypatch, case, expected):
    original, verify, required = load_entrypoints()
    output = tmp_path / "base/output"
    assets = json.loads((TASK / "image/asset-sources.json").read_text())["assets"]
    hashes = {item["destination"]: item.get("output_sha256", item["sha256"]) for item in assets}
    reference = VERIFY / "assets/FINAL_RESULTS_MMGBSA.dat"
    assert hashlib.sha256(reference.read_bytes()).hexdigest() == hashes["verify/assets/FINAL_RESULTS_MMGBSA.dat"]
    if case != "missing_output":
        output.mkdir(parents=True)
    if case in {"partial_output", "reference_outputs"}:
        for name in required[:1] if case == "partial_output" else required:
            asset = TASK / "oracle/assets" / name
            assert hashlib.sha256(asset.read_bytes()).hexdigest() == hashes["oracle/assets/" + name]
            shutil.copyfile(asset, output / name)
    meta = {"remote_output_dir": str(output), "hidden_reference_results": str(reference)}
    sandbox = Sandbox()

    async def compare():
        score = (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        assert score == expected
        if case == "missing_output":
            with pytest.raises(ArtifactTransferError):
                await _Artifacts(tmp_path / "without-opt-in").collect(sandbox, str(output), "output")
        manifest = yaml.safe_load((TASK / "task.yaml").read_text())
        assert manifest["artifacts"] == [
            "/home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/output"
        ]
        sink = _Artifacts(tmp_path / "run")
        await sink.collect(sandbox, str(output), "output", allow_missing=manifest["artifact_allow_missing"])
        if output.exists():
            shutil.rmtree(output)
        else:
            output.mkdir(parents=True)
            (output / "stale").touch()
        await sink.restore(sandbox)
        if case == "missing_output":
            assert not output.exists()
        monkeypatch.setattr(verify, "OUTPUT", output)
        monkeypatch.setattr(verify, "REFERENCE", reference)
        monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
        monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
        verify.main()
        rewards = json.loads((tmp_path / "rewards.json").read_text())["rewards"]
        assert rewards["overall"] == score

    asyncio.run(compare())
