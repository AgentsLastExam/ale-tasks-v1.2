"""Compare yeast v1.1 scoring and errors with ALE's separate-verifier snapshot."""

import ast
import asyncio
import csv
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
from types import SimpleNamespace

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/life_sciences/yeast_colony_detection"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/life_sciences/yeast_colony_detection"
original_scorer = source / "scripts/score_colonies.py"
migrated_scorer = task / "verify/score_colonies.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Yeast scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_colonies", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("yeast_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

# Use the release's unchanged evaluation and text conversion functions.
tree = ast.parse((source / "main.py").read_text())
entries = [
    node
    for node in tree.body
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    and node.name in {"evaluate", "_as_text", "_log_score"}
]
assert {node.name for node in entries} == {"evaluate", "_as_text", "_log_score"}
for node in entries:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *entries,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("yeast_probe")
logger.disabled = True
namespace = {"score_colony_outputs": scorer.score_colony_outputs, "logger": logger, "json": json}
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

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="yeast-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        answer = base / "output/answer.json"
        measurements = base / "output/measurements/RedColonies.csv"
        measurements.parent.mkdir(parents=True)
        reference = temp / "assets/RedColonies.csv"
        reference.parent.mkdir()
        if name == "release reference oracle":
            fixture = Path(os.environ["ALE_YEAST_REFERENCE_CSV"])
            expected_sha256 = json.loads((task / "image/asset-sources.json").read_text())[
                "reference_members"
            ]["ground_truth/RedColonies.csv"]
            assert hashlib.sha256(fixture.read_bytes()).hexdigest() == expected_sha256
            shutil.copyfile(fixture, measurements)
            shutil.copyfile(fixture, reference)
            with fixture.open(newline="") as source_file:
                count = sum(1 for _ in csv.DictReader(source_file))
            answer.write_text(json.dumps({"colony_count": count}))
        else:
            contents = "Location_Center_X,Location_Center_Y\n" + "".join(
                f"{i},{i + 1}\n" for i in range(68)
            )
            answer.write_text('{"colony_count": 68}')
            measurements.write_text(contents)
            reference.write_text(contents)
        mutate(base, answer, measurements, reference)
        cfg = SimpleNamespace(
            metadata={
                "answer_file": str(answer),
                "measurements_file": str(measurements),
                "reference_measurements_file": str(reference),
            }
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:  # noqa: BLE001
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=("output/answer.json", "output/measurements/RedColonies.csv"),
            preserve_file_directories=True,
        )
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "stale.txt").exists()

        old_cwd = Path.cwd()
        old_env = {
            name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.chdir(temp)
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = base / "output"
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:  # noqa: BLE001
                migrated = ("error", type(exc).__name__)
        finally:
            os.chdir(old_cwd)
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})")


def linked_outputs(base, answer, measurements, _reference):
    for path in (answer, measurements):
        target = base / ("saved-" + path.name)
        path.rename(target)
        path.symlink_to(target)
    (answer.parent / "unrelated-link").symlink_to("missing")


def missing_output_and_reference(_base, answer, _measurements, reference):
    answer.unlink()
    reference.unlink()


def different_header_newlines(_base, _answer, measurements, reference):
    prefix = b'Location_Center_X,Location_Center_Y,"Extra'
    measurements.write_bytes(
        prefix + b'\rColumn"\n' + b"".join(f"{i},{i + 1},0\n".encode() for i in range(68))
    )
    reference.write_bytes(
        prefix + b'\nColumn"\n' + b"".join(f"{i},{i + 1},100\n".encode() for i in range(68))
    )


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/yeast_colony_detection/base"]
    assert manifest["artifact_include_files"] == [
        "output/answer.json",
        "output/measurements/RedColonies.csv",
    ]
    assert manifest["artifact_preserve_file_directories"] is True
    cases = [
        ("valid", lambda b, a, m, r: None, ("score", 1.0)),
        ("different header newlines", different_header_newlines, ("score", 1.0)),
        (
            "incorrect count",
            lambda b, a, m, r: a.write_text('{"colony_count": 67}'),
            ("score", 0.0),
        ),
        ("missing answer", lambda b, a, m, r: a.unlink(), ("score", 0.0)),
        ("missing measurements", lambda b, a, m, r: m.unlink(), ("score", 0.0)),
        ("missing output", lambda b, a, m, r: shutil.rmtree(a.parent), ("score", 0.0)),
        ("missing task root", lambda b, a, m, r: shutil.rmtree(b), ("score", 0.0)),
        ("missing reference", lambda b, a, m, r: r.unlink(), ("error", "RuntimeError")),
        ("missing output and reference", missing_output_and_reference, ("score", 0.0)),
        (
            "reference is directory",
            lambda b, a, m, r: (r.unlink(), r.mkdir()),
            ("error", "IsADirectoryError"),
        ),
        (
            "output is directory",
            lambda b, a, m, r: (a.unlink(), a.mkdir()),
            ("error", "IsADirectoryError"),
        ),
        (
            "measurements is directory",
            lambda b, a, m, r: (m.unlink(), m.mkdir()),
            ("error", "IsADirectoryError"),
        ),
        (
            "invalid UTF-8",
            lambda b, a, m, r: a.write_bytes(b"\xff"),
            ("error", "UnicodeDecodeError"),
        ),
        ("linked outputs", linked_outputs, ("score", 1.0)),
    ]
    if os.environ.get("ALE_YEAST_REFERENCE_CSV"):
        cases.insert(0, ("release reference oracle", lambda b, a, m, r: None, ("score", 1.0)))
    for case in cases:
        await check_case(*case)


asyncio.run(main())
