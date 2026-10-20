"""Compare Mota's v1.1 milestone evaluation with ALE using a synthetic Judge.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO. No QEMU, real reference
frames, artifact transport, or external vision Judge is used.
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
import tempfile
import types
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
engine = Path(os.environ["ALE_V11_ENGINE_REPO"]).resolve(strict=True)
sys.path.insert(0, str(engine / "packages/ale-verify/src"))
from ale_verify import CheckResult, JudgeError, Verification

source = source_repo / "tasks/other/mota_exploration/main.py"
evaluation = source_repo / "tasks/utils/evaluation.py"
task = repo / "tasks/other/mota_exploration"
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
)
logger = logging.getLogger("mota-parity")
logger.disabled = True
source_tree = ast.parse(source.read_text())
evaluation_tree = ast.parse(evaluation.read_text())
names = {
    "JudgeInfrastructureError",
    "EvaluationContext",
    "collect_matching_files",
    "evaluate_milestone_mode",
}
nodes = [
    n
    for n in evaluation_tree.body
    if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names
]
assert {n.name for n in nodes} == names
for n in nodes:
    n.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
evalmod = types.ModuleType("tasks.utils.evaluation")
evalmod.__dict__.update(
    logger=logger, os=os, datetime=datetime, save_evaluation_results=lambda *args, **kwargs: None
)
exec(compile(ast.fix_missing_locations(module), str(evaluation), "exec"), evalmod.__dict__)  # noqa: S102
sys.modules["tasks.utils.evaluation"] = evalmod
nodes = [
    n for n in source_tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate"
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
original = {"logger": logger, "os": os}
exec(compile(ast.fix_missing_locations(module), str(source), "exec"), original)  # noqa: S102


async def compare(target, reference, floor):
    if target == b"JUDGE_ERROR":
        raise evalmod.JudgeInfrastructureError("synthetic infrastructure error")
    return {
        "score": float(target == reference),
        "vlm_response": "synthetic",
        "prompt": "synthetic",
        "model": "synthetic",
        "mode": "synthetic",
        "error": None,
    }


original["query_milestone"] = compare

spec = importlib.util.spec_from_file_location("mota_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def synthetic_judge(self, kind, name, *, prompt, files, rubric):
    data = [Path(p).read_bytes() for p in files]
    if data[0] == b"JUDGE_ERROR":
        raise JudgeError("synthetic infrastructure error")
    return self.check(name, CheckResult(float(data[0] == data[1])))


Verification.judge = synthetic_judge


class Sandbox:
    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def list_dir(self, path):
        return [p.name for p in Path(path).iterdir()]

    async def read_bytes(self, path):
        return Path(path).read_bytes()


def fixture(root):
    output = root / "output"
    refs = root / "reference"
    output.mkdir()
    refs.mkdir()
    for i in range(1, 4):
        payload = f"reference-{i}".encode()
        (output / f"{i}.png").write_bytes(payload)
        (refs / f"{i}.png").write_bytes(payload)
    return output, refs


async def check(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="mota-parity-", dir="/dev/shm") as d:
        root = Path(d)
        output, refs = fixture(root)
        mutate(root, output, refs)
        metadata = {
            "remote_output_dir": str(output),
            "reference_dir": str(refs),
            "variant_name": "mota_24_ez",
        }
        try:
            x = (
                "score",
                (await original["evaluate"](SimpleNamespace(metadata=metadata), Sandbox()))[0],
            )
        except evalmod.JudgeInfrastructureError:
            x = ("judge-error", None)
        verify.OUTPUT = output
        verify.REFERENCES = refs
        os.environ["ALE_VERIFICATION_PATH"] = str(root / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(root / "rewards.json")
        try:
            verify.main()
            y = ("score", json.loads((root / "rewards.json").read_text())["rewards"]["overall"])
        except JudgeError:
            y = ("judge-error", None)
        except Exception as exc:  # noqa: BLE001
            y = ("error", type(exc).__name__)
        print(name, x, y, flush=True)
        assert x == y == expected, name


def replace_dir_with_file(path):
    shutil.rmtree(path)
    path.write_bytes(b"not a directory")


def replace_file_with_dir(path):
    path.unlink()
    path.mkdir()


async def main():
    cases = [
        ("three correct", lambda r, o, p: None, ("score", 1.0)),
        ("two correct", lambda r, o, p: (o / "2.png").write_bytes(b"wrong"), ("score", 2 / 3)),
        ("missing floor", lambda r, o, p: (o / "2.png").unlink(), ("score", 2 / 3)),
        ("directory floor", lambda r, o, p: replace_file_with_dir(o / "2.png"), ("score", 2 / 3)),
        (
            "directory reference",
            lambda r, o, p: replace_file_with_dir(p / "2.png"),
            ("score", 2 / 3),
        ),
        ("no outputs", lambda r, o, p: shutil.rmtree(o), ("score", 0.0)),
        ("output file", lambda r, o, p: replace_dir_with_file(o), ("score", 0.0)),
        ("no references", lambda r, o, p: shutil.rmtree(p), ("score", 0.0)),
        ("empty references", lambda r, o, p: [q.unlink() for q in p.iterdir()], ("score", 0.0)),
        (
            "no output or references",
            lambda r, o, p: (shutil.rmtree(o), shutil.rmtree(p)),
            ("score", 0.0),
        ),
        (
            "judge failure",
            lambda r, o, p: (o / "1.png").write_bytes(b"JUDGE_ERROR"),
            ("judge-error", None),
        ),
    ]
    for case in cases:
        await check(*case)


if __name__ == "__main__":
    asyncio.run(main())
