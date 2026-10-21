"""Compare DiT v1.1 wrapper I/O and errors with ALE evidence capture.

The original and migrated scorer files are checked byte-for-byte, then the
scorer is replaced with a deterministic spy. This isolates text transport and
wrapper behavior; it does not run the real PyTorch scoring cases.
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
from types import ModuleType, SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/dit_pipeline_cfg_alignment_fid_256_001"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
old_task = (
    Path(os.environ["ALE_V11_STAGED_TASKS_REPO"]).resolve(strict=True)
    / "tasks/computing_math/dit_pipeline_cfg_alignment_fid_256_001"
)
tempfile.tempdir = "/dev/shm"
source_commit = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == source_commit
)
source = source_repo / "tasks/computing_math/dit_pipeline_cfg_alignment_fid_256_001"
assert (source / "scripts/score_outputs.py").read_bytes() == (
    task / "verify/score_outputs.py"
).read_bytes()
assets = json.loads((task / "image/asset-sources.json").read_text())["assets"]
reference_entry = next(
    x for x in assets if x["destination"] == "verify/assets/reference_pipeline_dit.py"
)
oracle_entry = next(x for x in assets if x["destination"] == "oracle/assets/pipeline_dit.py")
reference = (old_task / reference_entry["destination"]).read_bytes()
oracle = (old_task / oracle_entry["destination"]).read_bytes()
assert hashlib.sha256(reference).hexdigest() == reference_entry["output_sha256"]
assert hashlib.sha256(oracle).hexdigest() == oracle_entry["output_sha256"]

calls = []


def score_spy(submission, truth):
    calls.append((submission, truth))
    score = float(submission.replace("\r\n", "\n") == truth.replace("\r\n", "\n"))
    return SimpleNamespace(score=score, to_dict=lambda: {"score": score})


spy_module = ModuleType("score_outputs")
spy_module.score_submission_text = score_spy
sys.modules["score_outputs"] = spy_module
spec = importlib.util.spec_from_file_location("dit_ale_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
nodes = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    and node.name in {"_as_text", "evaluate"}
]
assert {node.name for node in nodes} == {"_as_text", "evaluate"}
for node in nodes:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("dit_capture_probe")
logger.disabled = True
original = {"asyncio": asyncio, "logger": logger, "json": json, "score_submission_text": score_spy}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def read_file(self, path):
        # The original computer SDK reads bytes and decodes strict UTF-8.
        return Path(path).read_bytes().decode("utf-8")

    async def read_bytes(self, path):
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
        shutil.copytree(
            self.stages.get(source_path, source_path), target, dirs_exist_ok=True, symlinks=True
        )

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True, symlinks=True)


async def check_case(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="dit-capture-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/pipeline_dit.py"
        truth = temp / "reference.py"
        output.parent.mkdir(parents=True)
        output.write_bytes(oracle)
        truth.write_bytes(reference)
        mutate(temp, base, output, truth)
        cfg = SimpleNamespace(metadata={"output_file": str(output), "reference_file": str(truth)})
        sandbox = Sandbox()
        calls.clear()
        try:
            source_result = ("score", (await original["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            source_result = ("error", type(exc).__name__)
        original_calls = calls[:]
        calls.clear()
        verify.OUTPUT, verify.REFERENCE = output, truth
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")

        def migrated_result():
            try:
                verify.main()
                return (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:
                return ("error", type(exc).__name__)

        live = migrated_result()
        if source_result != live or live != expected or calls != original_calls:
            raise AssertionError(
                f"{name}: original/live/expected={source_result}/{live}/{expected}; "
                f"scorer inputs equal={calls == original_calls}"
            )
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        root = base if manifest.get("artifact_include_files") else output.parent
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(root),
            "result",
            includes=tuple(manifest.get("artifact_include_files", ())),
            preserve_file_directories=bool(manifest.get("artifact_preserve_file_directories")),
        )
        shutil.rmtree(root, ignore_errors=True)
        await sink.restore(sandbox)
        calls.clear()
        restored = migrated_result()
        print(f"{name}: original/live/restored={source_result}/{live}/{restored}", flush=True)
        if restored != expected or calls != original_calls:
            raise AssertionError(f"{name}: captured evidence changed wrapper behavior")


def directory_output(_temp, _base, output, _truth):
    output.unlink()
    output.mkdir()


def missing_both(_temp, _base, output, truth):
    output.unlink()
    truth.unlink()


def crlf_output(_temp, _base, output, _truth):
    output.write_bytes(output.read_bytes().replace(b"\n", b"\r\n"))


def unselected_link(temp, _base, output, _truth):
    target = temp / "unselected"
    target.write_text("irrelevant")
    (output.parent / "other-link").symlink_to(target)


def selected_link(temp, _base, output, _truth):
    target = temp / "pipeline.py"
    output.rename(target)
    output.symlink_to(target)


async def main():
    cases = [
        (
            "invalid UTF-8",
            lambda _t, _b, o, _r: o.write_bytes(b"\xff"),
            ("error", "UnicodeDecodeError"),
        ),
        ("directory output", directory_output, ("error", "IsADirectoryError")),
        ("missing both", missing_both, ("score", 0.0)),
        ("missing reference", lambda _t, _b, _o, r: r.unlink(), ("error", "FileNotFoundError")),
        ("oracle", lambda *_: None, ("score", 1.0)),
        ("CRLF output", crlf_output, ("score", 1.0)),
        ("partial output", lambda _t, _b, o, _r: o.write_text("invalid"), ("score", 0.0)),
        ("unselected symlink", unselected_link, ("score", 1.0)),
        ("selected symlink", selected_link, ("score", 1.0)),
        ("missing output", lambda _t, _b, o, _r: o.unlink(), ("score", 0.0)),
        ("missing task root", lambda _t, b, _o, _r: shutil.rmtree(b), ("score", 0.0)),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
