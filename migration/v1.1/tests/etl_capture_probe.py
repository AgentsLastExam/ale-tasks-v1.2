"""Compare ETL's frozen evaluator with ALE's separate-verifier artifact capture."""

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
task = repo / "tasks/computing_math/data_pipeline_etl_instance_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/computing_math/data_pipeline_etl_instance_1"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("ETL scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("etl_verify", task / "verify/verify.py")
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
logger = logging.getLogger("etl_capture_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "tempfile": tempfile,
    "Path": Path,
    "score_output_bundle": scorer.score_output_bundle,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def exec(self, argv, **kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()


def fail_scoring(**_kwargs):
    raise RuntimeError("simulated scorer failure")


async def check_case(name, mutate, expected_score, fail=False):
    with tempfile.TemporaryDirectory(prefix="etl-capture-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        reference = temp / "assets"
        output.mkdir(parents=True)
        reference.mkdir()
        for filename in ("warehouse.db", "data_quality_report.json", "warehouse_summary.json"):
            shutil.copyfile(task / "oracle/assets" / filename, output / filename)
        shutil.copyfile(task / "verify/assets/warehouse.db", reference / "warehouse.db")
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_db": str(output / "warehouse.db"),
                "output_report": str(output / "data_quality_report.json"),
                "output_summary": str(output / "warehouse_summary.json"),
                "reference_db": str(reference / "warehouse.db"),
            }
        )
        sandbox = Sandbox()
        old_original = namespace["score_output_bundle"]
        old_migrated = verify.score_output_bundle
        if fail:
            namespace["score_output_bundle"] = verify.score_output_bundle = fail_scoring
        try:
            original = (await namespace["evaluate"](cfg, sandbox))[0]
            sink = _Artifacts(temp / "run")
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=(
                    "output/warehouse.db",
                    "output/data_quality_report.json",
                    "output/warehouse_summary.json",
                ),
            )
            shutil.rmtree(base, ignore_errors=True)
            (base / "output").mkdir(parents=True)
            (base / "stale.txt").write_text("must disappear")
            await sink.restore(sandbox)
            assert not (base / "stale.txt").exists()
            old_env = {
                key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
            }
            old_cwd = Path.cwd()
            try:
                os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
                os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
                verify.OUTPUT = output
                os.chdir(temp)
                verify.main()
                migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
            finally:
                os.chdir(old_cwd)
                for key, value in old_env.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
            assert original == migrated == expected_score, (name, original, migrated)
            print(f"{name}: original and ALE match ({migrated})")
        finally:
            namespace["score_output_bundle"] = old_original
            verify.score_output_bundle = old_migrated


def partial_report(_base, output, _reference):
    path = output / "data_quality_report.json"
    value = json.loads(path.read_text())
    value["extraction"]["raw_transaction_rows"] -= 1
    path.write_text(json.dumps(value))


def linked_database(base, output, _reference):
    path = output / "warehouse.db"
    target = base / "saved-warehouse.db"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


def directory_report(_base, output, _reference):
    path = output / "data_quality_report.json"
    path.unlink()
    path.mkdir()


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/data_pipeline_etl_instance_1/base"]
    assert manifest["artifact_include_files"] == [
        "output/warehouse.db",
        "output/data_quality_report.json",
        "output/warehouse_summary.json",
    ]
    assert manifest["verify"]["environment_mode"] == "separate"
    cases = [
        ("valid", lambda b, o, r: None, 1.0, False),
        ("partial report", partial_report, 5 / 6, False),
        ("missing database", lambda b, o, r: (o / "warehouse.db").unlink(), 0.0, False),
        ("missing report", lambda b, o, r: (o / "data_quality_report.json").unlink(), 0.0, False),
        ("missing summary", lambda b, o, r: (o / "warehouse_summary.json").unlink(), 0.0, False),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0, False),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0, False),
        ("missing reference", lambda b, o, r: (r / "warehouse.db").unlink(), 0.0, False),
        (
            "malformed report",
            lambda b, o, r: (o / "data_quality_report.json").write_text("{"),
            0.0,
            False,
        ),
        (
            "malformed database",
            lambda b, o, r: (o / "warehouse.db").write_bytes(b"invalid"),
            0.0,
            False,
        ),
        ("report is a directory", directory_report, 0.0, False),
        ("linked database", linked_database, 1.0, False),
        ("scorer failure", lambda b, o, r: None, 0.0, True),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
