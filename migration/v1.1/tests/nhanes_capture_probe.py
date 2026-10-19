"""Compare NHANES's frozen evaluator with ALE's separate-verifier capture."""

import ast
import asyncio
import csv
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
task = repo / "tasks/health_medicine/nhanes_confounder_sensitivity_analysis"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/health_medicine/nhanes_confounder_sensitivity_analysis"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("NHANES scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("nhanes_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
definitions = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    and node.name in {"_as_text", "_log_score", "evaluate"}
]
if {node.name for node in definitions} != {"_as_text", "_log_score", "evaluate"}:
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
logger = logging.getLogger("nhanes_capture_probe")
logger.disabled = True
namespace = {"logger": logger, "json": json, "score_output_bundle": scorer.score_output_bundle}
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

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()


def fail_scoring(**_kwargs):
    raise RuntimeError("simulated scorer failure")


async def check_case(name, mutate, expected_outcome, fail=False):
    with tempfile.TemporaryDirectory(prefix="nhanes-capture-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        reference = temp / "reference"
        output.mkdir(parents=True)
        reference.mkdir()
        names = ("hpyl_nsaid_subset.csv", "sensitivity_summary.csv")
        for filename in names:
            shutil.copyfile(task / "oracle/assets" / filename, output / filename)
            shutil.copyfile(task / "verify/assets" / filename, reference / filename)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "subset_output_file": str(output / names[0]),
                "summary_output_file": str(output / names[1]),
                "reference_subset_file": str(reference / names[0]),
                "reference_summary_file": str(reference / names[1]),
            }
        )
        sandbox = Sandbox()
        old_original = namespace["score_output_bundle"]
        old_migrated = verify.score_output_bundle
        if fail:
            namespace["score_output_bundle"] = verify.score_output_bundle = fail_scoring
        try:
            try:
                original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
            except Exception as exc:
                original = ("error", type(exc).__name__)
            sink = _Artifacts(temp / "run")
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=("output/hpyl_nsaid_subset.csv", "output/sensitivity_summary.csv"),
            )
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
            assert original == migrated, (name, original, migrated)
            if expected_outcome == "partial":
                assert migrated[0] == "score" and 0 < migrated[1] < 1, (name, migrated)
            else:
                assert migrated == expected_outcome, (name, migrated)
            print(f"{name}: original and ALE match ({migrated})")
        finally:
            namespace["score_output_bundle"] = old_original
            verify.score_output_bundle = old_migrated


def remove_last_subset_row(_base, output, _reference):
    path = output / "hpyl_nsaid_subset.csv"
    rows = path.read_bytes().splitlines(keepends=True)
    path.write_bytes(b"".join(rows[:-1]))


def linked_subset(base, output, _reference):
    path = output / "hpyl_nsaid_subset.csv"
    target = base / "saved-subset.csv"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


def directory_subset(_base, output, _reference):
    path = output / "hpyl_nsaid_subset.csv"
    path.unlink()
    path.mkdir()


def nonfinite_subset(_base, output, _reference):
    path = output / "hpyl_nsaid_subset.csv"
    with path.open(newline="") as stream:
        reader = csv.DictReader(stream)
        columns = reader.fieldnames
        rows = list(reader)
    rows[0][scorer.SUBSET_NUMERIC_COLUMNS[0]] = "NaN"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/nhanes_confounder_sensitivity_analysis/base"]
    assert manifest["artifact_include_files"] == [
        "output/hpyl_nsaid_subset.csv",
        "output/sensitivity_summary.csv",
    ]
    assert manifest["verify"]["environment_mode"] == "separate"
    cases = [
        ("valid", lambda b, o, r: None, ("score", 1.0), False),
        ("missing subset row", remove_last_subset_row, "partial", False),
        (
            "missing subset",
            lambda b, o, r: (o / "hpyl_nsaid_subset.csv").unlink(),
            ("score", 0.0),
            False,
        ),
        (
            "missing summary",
            lambda b, o, r: (o / "sensitivity_summary.csv").unlink(),
            ("score", 0.0),
            False,
        ),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0), False),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0), False),
        (
            "missing reference",
            lambda b, o, r: (r / "hpyl_nsaid_subset.csv").unlink(),
            ("score", 0.0),
            False,
        ),
        (
            "invalid UTF-8",
            lambda b, o, r: (o / "hpyl_nsaid_subset.csv").write_bytes(b"\xff"),
            ("score", 0.0),
            False,
        ),
        (
            "invalid schema",
            lambda b, o, r: (o / "sensitivity_summary.csv").write_text("foo\n1\n"),
            ("score", 0.0),
            False,
        ),
        (
            "UTF-8 BOM",
            lambda b, o, r: (o / "hpyl_nsaid_subset.csv").write_bytes(
                b"\xef\xbb\xbf" + (o / "hpyl_nsaid_subset.csv").read_bytes()
            ),
            ("score", 1.0),
            False,
        ),
        ("nonfinite numeric value", nonfinite_subset, ("error", "ValueError"), False),
        ("subset is a directory", directory_subset, ("score", 0.0), False),
        ("linked subset", linked_subset, ("score", 1.0), False),
        ("scorer failure", lambda b, o, r: None, ("error", "RuntimeError"), True),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
