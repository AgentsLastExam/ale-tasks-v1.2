"""Compare the frozen launcher and isolated ALE verifier with a synthetic payload."""

import ast
import asyncio
import importlib.util
import json
import logging
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import time
from types import SimpleNamespace
import uuid

import pytest

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts


TASK = Path(__file__).resolve().parents[2]
SOURCE = Path(os.environ.get("ALE_V11_SOURCE_REPO", "/nonexistent"))
COMMIT = "c53bb8d57a8cb456db207377a9901bcefb364ec1"
SOURCE_MAIN = "tasks/health_medicine/simglucose_safe_basal_control_instance_1/main.py"


def frozen_functions(source):
    code = subprocess.check_output(
        ["git", "-C", str(source), "show", f"{COMMIT}:{SOURCE_MAIN}"], text=True
    )
    tree = ast.parse(code)
    names = {"_remote_join", "_run_command", "_as_text", "_run_hidden_eval", "evaluate"}
    nodes = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    for node in nodes:
        node.decorator_list = []
    module = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
    return module


class LocalSession:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            "bash", "-lc", command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        return {"return_code": process.returncode, "stdout": stdout.decode(), "stderr": stderr.decode()}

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
        if sink := _kwargs.get("output_sink"):
            await sink("stdout", stdout)
            await sink("stderr", stderr)
        return SimpleNamespace(ok=process.returncode == 0,
                               stdout=stdout.decode(errors="replace"), stderr=stderr.decode())

    async def write_file(self, path, data, **_kwargs):
        Path(path).write_bytes(data)

    async def download_dir(self, source, destination):
        import shutil
        shutil.copytree(source, destination, dirs_exist_ok=True)

    async def upload_dir(self, source, destination):
        import shutil
        shutil.copytree(source, destination, dirs_exist_ok=True)


@pytest.mark.parametrize("mode", ["stub", "real_uv"])
@pytest.mark.parametrize("missing", [None, "pyproject.toml", "uv.lock"])
def test_launcher_missing_runtime_files(tmp_path, monkeypatch, missing, mode):
    if not SOURCE.is_dir():
        pytest.skip("set ALE_V11_SOURCE_REPO to the frozen v1.1 repository")
    sys_path = str(TASK / "verify")
    monkeypatch.syspath_prepend(sys_path)
    from score_hidden_summary import score_hidden_summary

    base = tmp_path / "base"
    runtime = base / "input/runtime_env"
    runtime.mkdir(parents=True)
    if mode == "real_uv":
        uv = shutil.which("uv")
        python = shutil.which("python3.11")
        if not uv or not python:
            pytest.skip("requires uv and Python 3.11")
        (runtime / "pyproject.toml").write_text(
            '[project]\nname = "synthetic"\nversion = "0.1.0"\n'
            'requires-python = ">=3.11,<3.12"\ndependencies = []\n'
            '[tool.uv]\npackage = false\n'
        )
        monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
        monkeypatch.setenv("UV_OFFLINE", "1")
        monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
        monkeypatch.setenv("UV_PYTHON", python)
        subprocess.run([uv, "lock", "--project", str(runtime)], check=True)
    else:
        for name in ("pyproject.toml", "uv.lock"):
            (runtime / name).write_text("synthetic\n")
    if missing:
        (runtime / missing).unlink()
    submission = base / "output/submission"
    submission.mkdir(parents=True)
    (submission / "controller.py").write_text("pass\n")
    (submission / "metadata.json").write_text("{}\n")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_uv = fake_bin / "uv"
    # The launcher uses bash -l; give only its subprocess an explicit PATH.
    environment_file = tmp_path / "bash-env"
    environment_file.write_text(f"export PATH={shlex.quote(str(fake_bin))}:$PATH\n")
    monkeypatch.setenv("BASH_ENV", str(environment_file))
    tmp_eval = tmp_path / "original-eval"
    tmp_eval.mkdir()
    summary = {"episodes": 72, "mean_tir_70_180": 0.5, "catastrophic_episode_count": 0}
    summary_path = tmp_eval / "summary"
    if mode == "real_uv":
        fake_uv.symlink_to(uv)
        (tmp_eval / "hidden.py").write_text(
            "import json, sys\n"
            "from pathlib import Path\n"
            f"Path(sys.argv[-1]).write_text({json.dumps(json.dumps({'summary': summary}))})\n"
        )
    else:
        # The stub models successful simulation, not dependency resolution.
        fake_uv.write_text(f"#!/bin/sh\nprintf '%s' {shlex.quote(json.dumps({'summary': summary}))} > \"$9\"\n")
        fake_uv.chmod(0o755)
    metadata = {
        "task_dir": str(base), "runtime_pyproject": str(runtime / "pyproject.toml"),
        "runtime_lock": str(runtime / "uv.lock"), "eval_runtime_dir": str(tmp_eval / "runtime"),
        "hidden_evaluator": str(tmp_eval / "hidden.py"), "submission_dir": str(submission),
        "controller_output": str(submission / "controller.py"), "metadata_output": str(submission / "metadata.json"),
        "remote_output_dir": str(base / "output"), "hidden_summary_path": str(summary_path),
        "eval_status_path": str(tmp_eval / "status"), "eval_log_path": str(tmp_eval / "log"),
    }
    logger = logging.getLogger("simglucose-test")
    namespace = dict(asyncio=asyncio, json=json, logging=logging, math=math, os=os,
                     shlex=shlex, time=time, uuid=uuid, PurePosixPath=Path,
                     Any=object, Optional=object, cb=SimpleNamespace(DesktopSession=object),
                     EVAL_TMP_DIR=str(tmp_eval), EVAL_TIMEOUT_S=5, EVAL_POLL_INTERVAL_S=0.05,
                     EVAL_TRANSPORT_TIMEOUT_S=2, logger=logger, score_hidden_summary=score_hidden_summary,
                     _score_reason=lambda _: "stub")
    tree = frozen_functions(SOURCE)
    tree.body.insert(0, ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0))
    exec(compile(ast.fix_missing_locations(tree), SOURCE_MAIN, "exec"), namespace)

    async def original():
        return await namespace["evaluate"](SimpleNamespace(metadata=metadata), LocalSession())

    if missing is None:
        assert asyncio.run(original()) == [0.5]
    else:
        with pytest.raises(RuntimeError, match="hidden eval failed"):
            asyncio.run(original())

    async def transfer():
        sink = _Artifacts(tmp_path / "artifacts")
        sandbox = LocalSession()
        for directory in ("input", "output"):
            await sink.collect(sandbox, str(base / directory), directory)
        await sink.restore(sandbox)
        assert (runtime / "pyproject.toml").exists() == (missing != "pyproject.toml")
        assert (runtime / "uv.lock").exists() == (missing != "uv.lock")

    asyncio.run(transfer())

    spec = importlib.util.spec_from_file_location("simglucose_verify", TASK / "verify/verify.py")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    verifier.ROOT = base
    verifier.SUBMISSION = submission
    verifier.REFERENCE = tmp_path / "reference"
    old_path = verifier.Path
    verifier.Path = lambda path: tmp_path / "ale-summary.json" if path == "/tmp/simglucose-hidden-summary.json" else old_path(path)
    real_run = subprocess.run

    def simulator(command, *args, **kwargs):
        if isinstance(command, list) and command[0] == "/opt/simglucose-eval/.venv/bin/python":
            Path(command[-1]).write_text(json.dumps({"summary": summary}))
            return SimpleNamespace(returncode=0)
        return real_run(command, *args, **kwargs)

    monkeypatch.setattr(verifier.subprocess, "run", simulator)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    if missing is None:
        verifier.main()
        assert json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"] == 0.5
    else:
        with pytest.raises(subprocess.CalledProcessError):
            verifier.main()
        assert not (tmp_path / "rewards.json").exists()


@pytest.mark.parametrize("change", ["bad_lock", "unavailable_dependency"])
def test_changed_runtime_remains_a_known_boundary(tmp_path, monkeypatch, change):
    """Exercise real uv resolution with no actual evaluator reference mounted."""
    if not SOURCE.is_dir():
        pytest.skip("set ALE_V11_SOURCE_REPO to the frozen v1.1 repository")
    uv, python = shutil.which("uv"), shutil.which("python3.11")
    if not uv or not python:
        pytest.skip("requires uv and Python 3.11")
    monkeypatch.syspath_prepend(str(TASK / "verify"))
    from score_hidden_summary import score_hidden_summary

    base = tmp_path / "base"
    runtime = base / "input/runtime_env"
    runtime.mkdir(parents=True)
    project = runtime / "pyproject.toml"
    project.write_text(
        '[project]\nname = "synthetic"\nversion = "0.1.0"\n'
        'requires-python = ">=3.11,<3.12"\ndependencies = []\n'
        '[tool.uv]\npackage = false\n'
    )
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "uv-cache"))
    monkeypatch.setenv("UV_OFFLINE", "1")
    monkeypatch.setenv("UV_PYTHON_DOWNLOADS", "never")
    monkeypatch.setenv("UV_PYTHON", python)
    subprocess.run([uv, "lock", "--project", str(runtime)], check=True)
    if change == "bad_lock":
        (runtime / "uv.lock").write_text("not a valid TOML lock = [\n")
    else:
        project.write_text(project.read_text().replace(
            "dependencies = []", 'dependencies = ["synthetic-unavailable-codex-probe==1.0"]'
        ))

    submission = base / "output/submission"
    submission.mkdir(parents=True)
    (submission / "controller.py").write_text("pass\n")
    (submission / "metadata.json").write_text("{}\n")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    (fake_bin / "uv").symlink_to(uv)
    bash_env = tmp_path / "bash-env"
    bash_env.write_text(f"export PATH={shlex.quote(str(fake_bin))}:$PATH\n")
    monkeypatch.setenv("BASH_ENV", str(bash_env))
    eval_dir = tmp_path / "original-eval"
    eval_dir.mkdir()
    summary = {"episodes": 72, "mean_tir_70_180": 0.5, "catastrophic_episode_count": 0}
    hidden = eval_dir / "hidden.py"
    hidden.write_text(
        "import sys\nfrom pathlib import Path\n"
        f"Path(sys.argv[-1]).write_text({json.dumps(json.dumps({'summary': summary}))})\n"
    )
    metadata = {
        "task_dir": str(base), "runtime_pyproject": str(project),
        "runtime_lock": str(runtime / "uv.lock"), "eval_runtime_dir": str(eval_dir / "runtime"),
        "hidden_evaluator": str(hidden), "submission_dir": str(submission),
        "controller_output": str(submission / "controller.py"),
        "metadata_output": str(submission / "metadata.json"),
        "remote_output_dir": str(base / "output"), "hidden_summary_path": str(eval_dir / "summary"),
        "eval_status_path": str(eval_dir / "status"), "eval_log_path": str(eval_dir / "log"),
    }
    namespace = dict(
        asyncio=asyncio, json=json, logging=logging, math=math, os=os, shlex=shlex,
        time=time, uuid=uuid, PurePosixPath=Path, Any=object, Optional=object,
        cb=SimpleNamespace(DesktopSession=object), EVAL_TMP_DIR=str(eval_dir),
        EVAL_TIMEOUT_S=5, EVAL_POLL_INTERVAL_S=0.05, EVAL_TRANSPORT_TIMEOUT_S=2,
        logger=logging.getLogger("simglucose-runtime-change"),
        score_hidden_summary=score_hidden_summary, _score_reason=lambda _: "stub",
    )
    tree = frozen_functions(SOURCE)
    tree.body.insert(0, ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0))
    exec(compile(ast.fix_missing_locations(tree), SOURCE_MAIN, "exec"), namespace)

    with pytest.raises(RuntimeError, match="hidden eval failed"):
        asyncio.run(namespace["evaluate"](SimpleNamespace(metadata=metadata), LocalSession()))

    spec = importlib.util.spec_from_file_location("simglucose_verify_change", TASK / "verify/verify.py")
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    verifier.ROOT, verifier.SUBMISSION, verifier.REFERENCE = base, submission, tmp_path / "reference"
    old_path = verifier.Path
    verifier.Path = lambda path: tmp_path / "ale-summary.json" if path == "/tmp/simglucose-hidden-summary.json" else old_path(path)
    original_run = subprocess.run

    def synthetic_simulator(command, *args, **kwargs):
        if isinstance(command, list) and command[0] == "/opt/simglucose-eval/.venv/bin/python":
            Path(command[-1]).write_text(json.dumps({"summary": summary}))
            return SimpleNamespace(returncode=0)
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(verifier.subprocess, "run", synthetic_simulator)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    verifier.main()
    assert json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"] == 0.5
