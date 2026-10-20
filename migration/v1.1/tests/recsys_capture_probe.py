"""Compare synthetic recsys scores in v1.1 and ALE artifact capture.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO. Uses a local Sandbox
substitute and synthetic fixtures, not the original assets or Docker.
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
from pathlib import Path
from types import SimpleNamespace

import yaml

repo = Path(__file__).resolve().parents[3]
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
engine = Path(os.environ["ALE_V11_ENGINE_REPO"]).resolve(strict=True)
for package in ("ale-core", "ale-run", "ale-verify"):
    sys.path.insert(0, str(engine / "packages" / package / "src"))
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

task = repo / "tasks/computing_math/recsys_cold_start_instance_1"
source = source_repo / "tasks/computing_math/recsys_cold_start_instance_1"
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
)
source_tree = ast.parse((source / "main.py").read_text())
scorer_tree = ast.parse((task / "verify/score_outputs.py").read_text())
source_defs = {x.name: x for x in source_tree.body if isinstance(x, ast.FunctionDef)}
scorer_defs = {x.name: x for x in scorer_tree.body if isinstance(x, ast.FunctionDef)}
assert len(scorer_defs) == 18
for name, node in scorer_defs.items():
    assert ast.dump(node, include_attributes=False) == ast.dump(
        source_defs[name], include_attributes=False
    ), name


def assignments(tree):
    return {
        n.targets[0].id: n
        for n in tree.body
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
    }


source_constants = assignments(source_tree)
scorer_constants = assignments(scorer_tree)
assert len(scorer_constants) == 12
for name, node in scorer_constants.items():
    assert ast.dump(node, include_attributes=False) == ast.dump(
        source_constants[name], include_attributes=False
    ), name

spec = importlib.util.spec_from_file_location("score_outputs", task / "verify/score_outputs.py")
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("recsys_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
nodes = [
    n
    for n in source_tree.body
    if isinstance(n, ast.AsyncFunctionDef) and n.name in {"_read_remote_bytes", "evaluate"}
]
assert len(nodes) == 2
for n in nodes:
    n.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("recsys-parity")
logger.disabled = True
original = {
    "logger": logger,
    "score_submission": scorer.score_submission,
    "REQUIRED_OUTPUT_FILES": scorer.REQUIRED_OUTPUT_FILES,
    "json": json,
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def read_file(self, path):
        return Path(path).read_text()

    async def exec(self, argv, **kwargs):
        staging = len(argv) > 2 and argv[1] == "-c" and "ale-artifact-" in argv[2]
        if staging:
            argv = [*argv]
            argv[2] = argv[2].replace("dir='/tmp'", "dir='/dev/shm'")
        elif argv[0] == "rm" and argv[-1] in self.stages:
            argv = [*argv[:-1], self.stages.pop(argv[-1])]
        p = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, err = await asyncio.wait_for(p.communicate(), 30)
        if staging and p.returncode == 0:
            data = json.loads(out)
            actual = data["stage"]
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            data["stage"] = guest
            out = json.dumps(data).encode()
        return SimpleNamespace(ok=p.returncode == 0, stdout=out.decode(), stderr=err.decode())

    async def download_dir(self, src, dst):
        shutil.copytree(self.stages.get(src, src), dst, dirs_exist_ok=True)

    async def upload_dir(self, src, dst):
        shutil.copytree(src, dst, dirs_exist_ok=True)


def create_fixture(root):
    base = root / "base"
    inputs = base / "input"
    outputs = base / "output"
    inputs.mkdir(parents=True)
    outputs.mkdir()
    (inputs / "interactions.csv").write_text(
        "user_id,item_id,rating,watch_percentage,timestamp\n"
        + "".join(f"1,{i},5,1,2026-01-0{i}\n" for i in range(1, 6))
    )
    (inputs / "item_metadata.csv").write_text(
        "item_id,is_cold_start\n" + "".join(f"{i},false\n" for i in range(1, 6)) + "10,true\n"
    )
    data = {
        "predictions_warm.csv": "user_id,item_id,predicted_rating,rank\n1,5,5,1\n",
        "predictions_cold.csv": "user_id,item_id,predicted_score,rank\n1,10,1,1\n",
        "predictions_combined.csv": "user_id,item_id,predicted_score,rank,item_type\n1,5,1,1,warm\n1,10,0.5,2,cold\n",
        "evaluation_report.json": json.dumps(
            {
                "warm_items": {"NDCG@10": 1, "HitRate@10": 1, "RMSE": 0},
                "cold_items": {},
                "combined": {},
            }
        ),
        "model_config.json": json.dumps(
            {
                "warm_model": {"type": "test", "rank": 1},
                "cold_model": {"type": "test"},
                "hybrid": {"method": "test"},
                "data_split": {
                    "method": "temporal",
                    "train_ratio": 0.7,
                    "val_ratio": 0.1,
                    "test_ratio": 0.2,
                },
            }
        ),
    }
    for name, contents in data.items():
        (outputs / name).write_text(contents)
    reference = root / "reference"
    reference.mkdir()
    (reference / "predictions_cold.csv").write_text(data["predictions_cold.csv"])
    return base, reference


def delete_file(base, path):
    (base / path).unlink()


def as_directory(base, path):
    p = base / path
    p.unlink()
    p.mkdir()
    (p / "irrelevant").write_text("x")


def as_symlink(root, base, path):
    p = base / path
    dest = root / "linked-file"
    p.rename(dest)
    p.symlink_to(dest)


async def check(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="recsys-parity-", dir="/dev/shm") as d:
        root = Path(d)
        base, reference = create_fixture(root)
        mutate(root, base, reference)
        sandbox = Sandbox()
        captured = []

        def track(*args, **kwargs):
            result = scorer.score_submission(*args, **kwargs)
            captured.append(result)
            return result

        original["score_submission"] = track
        verify.score_submission = track
        meta = {
            "interactions_file": str(base / "input/interactions.csv"),
            "item_metadata_file": str(base / "input/item_metadata.csv"),
            "reference_dir": str(reference),
            "remote_output_dir": str(base / "output"),
        }
        first = (await original["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        original_result = captured.pop() if captured else None
        assert not captured
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(root / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=tuple(manifest["artifact_include_files"])
        )
        shutil.rmtree(base, ignore_errors=True)
        await sink.restore(sandbox)
        verify.ROOT = base
        work = root / "verifier"
        work.mkdir()
        shutil.copytree(reference, work / "assets")
        old_cwd = Path.cwd()
        try:
            os.chdir(work)
            os.environ["ALE_VERIFICATION_PATH"] = str(root / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(root / "rewards.json")
            verify.main()
        finally:
            os.chdir(old_cwd)
        second = json.loads((root / "rewards.json").read_text())["rewards"]["overall"]
        migrated_result = captured.pop() if captured else None
        assert not captured
        print(name, first, second, flush=True)
        assert first == second == expected, name
        assert original_result == migrated_result, name


async def main():
    cases = [
        ("complete", lambda r, b, p: None, 1.0),
        (
            "no cold predictions",
            lambda r, b, p: delete_file(b, "output/predictions_cold.csv"),
            4 / 6,
        ),
        ("no config", lambda r, b, p: delete_file(b, "output/model_config.json"), 0.5),
        (
            "invalid JSON",
            lambda r, b, p: (b / "output/evaluation_report.json").write_text("{"),
            0.0,
        ),
        (
            "invalid UTF8",
            lambda r, b, p: (b / "output/predictions_warm.csv").write_bytes(b"\xff"),
            0.0,
        ),
        ("output directory", lambda r, b, p: as_directory(b, "output/predictions_cold.csv"), 4 / 6),
        ("missing input", lambda r, b, p: delete_file(b, "input/interactions.csv"), 0.0),
        ("input directory", lambda r, b, p: as_directory(b, "input/interactions.csv"), 0.0),
        (
            "bad input schema",
            lambda r, b, p: (b / "input/interactions.csv").write_text("user_id\n1\n"),
            0.0,
        ),
        ("linked input", lambda r, b, p: as_symlink(r, b, "input/interactions.csv"), 1.0),
        ("linked output", lambda r, b, p: as_symlink(r, b, "output/predictions_warm.csv"), 1.0),
        ("missing reference", lambda r, b, p: (p / "predictions_cold.csv").unlink(), 0.0),
        ("missing output root", lambda r, b, p: shutil.rmtree(b / "output"), 0.0),
    ]
    for case in cases:
        await check(*case)


if __name__ == "__main__":
    asyncio.run(main())
