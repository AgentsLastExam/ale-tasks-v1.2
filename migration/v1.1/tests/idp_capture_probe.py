"""Compare IDP's v1.1 evaluator and ALE's separate-verifier capture."""

import ast
import asyncio
import csv
import importlib.util
import json
import logging
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/life_sciences/idp_ensemble_scoring"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/life_sciences/idp_ensemble_scoring"
original_scorer = source / "scripts/verify_output.py"
migrated_scorer = task / "verify/score_output.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("IDP scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("idp_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
definitions = [
    node
    for node in tree.body
    if isinstance(node, ast.AsyncFunctionDef) and node.name in {"_run_command", "evaluate"}
]
if {node.name for node in definitions} != {"_run_command", "evaluate"}:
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
logger = logging.getLogger("idp_capture_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "math": math,
    "_read_script": lambda name: (source / "scripts" / name).read_text(encoding="utf-8"),
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.interface = self

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }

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

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, text):
        Path(path).write_text(text, encoding="utf-8")


def write_fixture(path):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Method", "Total", "CS", "JC", "NOE/PRE"])
        for number in range(1, 6):
            writer.writerow([f"Model{number}", "0.10", "0.20", "0.30", "0.40"])


def partial(_base, output, _reference):
    path = output / "Final_Output.csv"
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    rows[1][2] = "0.80"
    with path.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows(rows)


def directory_output(_base, output, _reference):
    path = output / "Final_Output.csv"
    path.unlink()
    path.mkdir()


def linked_output(base, output, _reference):
    path = output / "Final_Output.csv"
    target = base / "saved.csv"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(prefix="idp-capture-case-") as directory:
        temp = Path(directory)
        base = temp / "default"
        output = base / "output"
        reference = temp / "reference"
        output.mkdir(parents=True)
        reference.mkdir()
        write_fixture(reference / "Expected_Final_Output.csv")
        shutil.copyfile(reference / "Expected_Final_Output.csv", output / "Final_Output.csv")
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_file": str(output / "Final_Output.csv"),
                "reference_dir": str(reference),
                "reference_file": str(reference / "Expected_Final_Output.csv"),
            }
        )
        sandbox = Sandbox()
        namespace["EVAL_TMP_DIR"] = str(temp / "original-eval")
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=("output/Final_Output.csv",))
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
            verify.OUTPUT = output / "Final_Output.csv"
            verify.REFERENCE = reference / "Expected_Final_Output.csv"
            os.chdir(task / "verify")
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:
                migrated = ("error", type(exc).__name__)
        finally:
            os.chdir(old_cwd)
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_outcome, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/idp_ensemble_scoring/default"]
    assert manifest["artifact_include_files"] == ["output/Final_Output.csv"]
    assert manifest["verify"]["environment_mode"] == "separate"
    cases = [
        ("valid", lambda b, o, r: None, ("score", 1.0)),
        ("one mismatched cell", partial, ("score", 0.95)),
        ("missing output", lambda b, o, r: (o / "Final_Output.csv").unlink(), ("score", 0.0)),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing reference",
            lambda b, o, r: (r / "Expected_Final_Output.csv").unlink(),
            ("error", "RuntimeError"),
        ),
        (
            "missing reference directory",
            lambda b, o, r: shutil.rmtree(r),
            ("error", "RuntimeError"),
        ),
        (
            "invalid reference",
            lambda b, o, r: (r / "Expected_Final_Output.csv").write_text("bad\n"),
            ("error", "RuntimeError"),
        ),
        (
            "invalid UTF-8",
            lambda b, o, r: (o / "Final_Output.csv").write_bytes(b"\xff"),
            ("score", 0.0),
        ),
        (
            "invalid schema",
            lambda b, o, r: (o / "Final_Output.csv").write_text("bad\n"),
            ("score", 0.0),
        ),
        (
            "nonfinite number",
            lambda b, o, r: (o / "Final_Output.csv").write_text(
                (o / "Final_Output.csv").read_text().replace("0.20", "NaN", 1)
            ),
            ("score", 0.0),
        ),
        (
            "UTF-8 BOM",
            lambda b, o, r: (o / "Final_Output.csv").write_bytes(
                b"\xef\xbb\xbf" + (o / "Final_Output.csv").read_bytes()
            ),
            ("score", 1.0),
        ),
        ("selected output is a directory", directory_output, ("score", 0.0)),
        ("linked output", linked_output, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
