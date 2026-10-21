"""Compare cost optimization's v1.1 evaluator and ALE artifact restoration."""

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
task = repo / "tasks/computing_math/cost_optimization_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/computing_math/cost_optimization_1"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Cost optimization scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("cost_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
entry = next(
    node
    for node in tree.body
    if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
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
logger = logging.getLogger("cost_optimization_probe")
logger.disabled = True
namespace = {"logger": logger, "score_output_bundle": scorer.score_output_bundle}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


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


def fail_scoring(**_kwargs):
    raise RuntimeError("simulated scorer failure")


async def check_case(name, mutate, expected_outcome, fail=False):
    with tempfile.TemporaryDirectory(prefix="cost-optimization-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        reference = temp / "assets"
        output.mkdir(parents=True)
        reference.mkdir()
        for filename in ("optimization_report.json", "savings_summary.csv"):
            shutil.copyfile(task / "oracle/assets" / filename, output / filename)
        for filename in ("optimization_report.json", "source_manifest.json"):
            shutil.copyfile(task / "verify/assets" / filename, reference / filename)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_report": str(output / "optimization_report.json"),
                "output_summary": str(output / "savings_summary.csv"),
                "reference_report": str(reference / "optimization_report.json"),
                "reference_manifest": str(reference / "source_manifest.json"),
            }
        )
        sandbox = Sandbox()
        original_scorer = namespace["score_output_bundle"]
        migrated_scorer = verify.score_output_bundle
        if fail:
            namespace["score_output_bundle"] = verify.score_output_bundle = fail_scoring
        try:
            try:
                original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
            except Exception as exc:  # noqa: BLE001
                original = ("error", type(exc).__name__)
            sink = _Artifacts(temp / "run")
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=(
                    "output/optimization_report.json",
                    "output/savings_summary.csv",
                ),
            )
            shutil.rmtree(base, ignore_errors=True)
            (base / "output").mkdir(parents=True)
            (base / "stale.txt").write_text("must disappear")
            await sink.restore(sandbox)
            assert not (base / "stale.txt").exists()
            old_env = {
                key: os.environ.get(key)
                for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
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
                        json.loads((temp / "rewards.json").read_text())["rewards"][
                            "overall"
                        ],
                    )
                except Exception as exc:  # noqa: BLE001
                    migrated = ("error", type(exc).__name__)
            finally:
                for key, value in old_env.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
            assert original == migrated == expected_outcome, (name, original, migrated)
            print(f"{name}: original and ALE match ({migrated})")
        finally:
            namespace["score_output_bundle"] = original_scorer
            verify.score_output_bundle = migrated_scorer


def linked_output(base, output, _reference):
    path = output / "optimization_report.json"
    target = base / "saved-report.json"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


def incomplete_summary(_base, output, _reference):
    path = output / "optimization_report.json"
    report = json.loads(path.read_text())
    report["executive_summary"]["total_resources_analyzed"] = None
    path.write_text(json.dumps(report))


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/cost_optimization_1/base"]
    assert manifest["artifact_include_files"] == [
        "output/optimization_report.json",
        "output/savings_summary.csv",
    ]
    cases = [
        ("valid", lambda b, o, r: None, ("score", 1.0), False),
        ("incomplete summary", incomplete_summary, ("score", 0.991176), False),
        (
            "missing report",
            lambda b, o, r: (o / "optimization_report.json").unlink(),
            ("score", 0.0),
            False,
        ),
        (
            "missing summary",
            lambda b, o, r: (o / "savings_summary.csv").unlink(),
            ("score", 0.0),
            False,
        ),
        (
            "missing output directory",
            lambda b, o, r: shutil.rmtree(o),
            ("score", 0.0),
            False,
        ),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0), False),
        (
            "missing reference",
            lambda b, o, r: (r / "source_manifest.json").unlink(),
            ("score", 0.0),
            False,
        ),
        (
            "invalid report",
            lambda b, o, r: (o / "optimization_report.json").write_text("{"),
            ("score", 0.0),
            False,
        ),
        (
            "invalid CSV",
            lambda b, o, r: (o / "savings_summary.csv").write_bytes(b"\xff"),
            ("score", 0.0),
            False,
        ),
        (
            "report starts with BOM",
            lambda b, o, r: (o / "optimization_report.json").write_bytes(
                b"\xef\xbb\xbf" + (o / "optimization_report.json").read_bytes()
            ),
            ("score", 1.0),
            False,
        ),
        (
            "report is a directory",
            lambda b, o, r: (
                (o / "optimization_report.json").unlink(),
                (o / "optimization_report.json").mkdir(),
            ),
            ("score", 0.0),
            False,
        ),
        ("linked report", linked_output, ("score", 1.0), False),
        ("scorer failure", lambda b, o, r: None, ("error", "RuntimeError"), True),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
