"""Compare release and migrated missing-output gates through ALE capture.

The local sandbox double does not run Docker, Blender, or the vision judge.
"""

import ast
import asyncio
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


def load_original():
    checkout = os.environ.get("ALE_V11_SOURCE_REPO")
    if not checkout:
        pytest.skip("set ALE_V11_SOURCE_REPO to the frozen v1.1 checkout")
    actual = subprocess.check_output(
        ["git", "-C", checkout, "rev-parse", "HEAD"], text=True
    ).strip()
    assert actual == SOURCE_COMMIT
    source = Path(checkout) / "tasks/engineering/2d_drawings_to_3d_building_model/main.py"
    names = {"_log_missing", "evaluate"}
    tree = ast.parse(source.read_text())
    functions = [
        node for node in tree.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name in names
    ]
    assert {node.name for node in functions} == names
    for node in functions:
        node.decorator_list = []
    module = ast.fix_missing_locations(ast.Module(body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *functions,
    ], type_ignores=[]))
    logger = logging.getLogger(__name__)
    logger.disabled = True

    async def blender(_session):
        return "/synthetic/blender"

    namespace = {"logger": logger, "_resolve_remote_blender": blender}
    exec(compile(module, str(source), "exec"), namespace)
    return namespace


def load_migrated():
    sys.path.insert(0, str(VERIFY))
    spec = importlib.util.spec_from_file_location("building_verify", VERIFY / "verify.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, destination):
        shutil.copytree(source, destination, dirs_exist_ok=True)

    async def upload_dir(self, source, destination):
        shutil.copytree(source, destination, dirs_exist_ok=True)


@pytest.mark.parametrize("case", ["missing_output", "empty_output", "missing_obj", "missing_blend"])
def test_missing_outputs_match_after_capture(tmp_path, monkeypatch, case):
    original = load_original()
    verify = load_migrated()
    output = tmp_path / "base/output"
    if case != "missing_output":
        output.mkdir(parents=True)
    if case == "missing_obj":
        (output / "model.blend").write_text("synthetic")
    if case == "missing_blend":
        (output / "model.obj").write_text("synthetic")
    meta = {
        "variant_name": "base", "remote_output_dir": str(output),
        "output_obj": str(output / "model.obj"),
        "output_blend": str(output / "model.blend"),
        "reference_eval_config": str(tmp_path / "missing-reference.json"),
        "reference_renders_dir": str(tmp_path / "missing-renders"),
    }
    sandbox = Sandbox()

    async def compare():
        score = (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        assert score == 0.0
        if case == "missing_output":
            with pytest.raises(ArtifactTransferError):
                await _Artifacts(tmp_path / "without-opt-in").collect(
                    sandbox, str(output), "output"
                )
        manifest = yaml.safe_load((TASK / "task.yaml").read_text())
        assert manifest["artifacts"] == [
            "/home/user/2d_drawings_to_3d_building_model/base/output"
        ]
        sink = _Artifacts(tmp_path / "run")
        await sink.collect(
            sandbox, str(output), "output", allow_missing=manifest["artifact_allow_missing"]
        )
        if output.exists():
            shutil.rmtree(output)
        else:
            # A separate verifier's preexisting output must also be removed.
            output.mkdir(parents=True)
            (output / "stale").touch()
        await sink.restore(sandbox)
        if case == "missing_output":
            assert not output.exists()
        monkeypatch.setattr(verify, "OUTPUT", output)
        monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
        monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
        verify.main()
        rewards = json.loads((tmp_path / "rewards.json").read_text())["rewards"]
        assert rewards["overall"] == score
        assert set(rewards.values()) == {0.0}

    asyncio.run(compare())
