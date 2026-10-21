"""Compare v1.1 trajectory artifact handling using a small synthetic scorer."""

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
from pathlib import Path
from types import SimpleNamespace

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/engineering/aerospace_low_thrust_trajectory"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/engineering/aerospace_low_thrust_trajectory"
scorer_path = (
    "tasks/engineering/aerospace_low_thrust_trajectory/scripts/score_outputs.py"
)
if (source / "scripts/score_outputs.py").read_bytes() != (
    task / "verify" / scorer_path
).read_bytes():
    raise ValueError("Trajectory scorer differs from the frozen release")

FILES = (
    "results.json",
    "tier2_trajectory.npy",
    "tier3_trajectory.npy",
    "tier3_control.npy",
)
calls = {"validate": 0, "score": 0}


class EvaluatorReferenceError(Exception):
    pass


def validate_reference(reference):
    calls["validate"] += 1
    if set(reference) != set(FILES) or any(
        value != b"valid" for value in reference.values()
    ):
        raise EvaluatorReferenceError("invalid synthetic reference")


def score_submission(output, reference):
    calls["score"] += 1
    if b"raise" in output.values():
        raise RuntimeError("simulated scorer failure")
    score = 1.0 if output == reference else 0.5
    return SimpleNamespace(score=score, to_dict=lambda: {"score": score})


# Only the orchestration is under test: no numerical trajectory scorer or large assets are loaded.
fake_module = types.ModuleType(scorer_path.removesuffix(".py").replace("/", "."))
fake_module.REQUIRED_FILES = FILES
fake_module.EvaluatorReferenceError = EvaluatorReferenceError
fake_module.validate_reference = validate_reference
fake_module.score_submission = score_submission
sys.modules[fake_module.__name__] = fake_module
spec = importlib.util.spec_from_file_location(
    "aerospace_verify", task / "verify/verify.py"
)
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
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        entry,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("aerospace_capture_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "REQUIRED_OUTPUT_FILES": FILES,
    "EvaluatorReferenceError": EvaluatorReferenceError,
    "validate_reference": validate_reference,
    "score_submission": score_submission,
}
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

    async def read_bytes(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(prefix="aerospace-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        reference = temp / "references"
        output.mkdir(parents=True)
        reference.mkdir()
        for filename in FILES:
            (output / filename).write_bytes(b"valid")
            (reference / filename).write_bytes(b"valid")
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "reference_files": {name: str(reference / name) for name in FILES},
                "candidate_files": {name: str(output / name) for name in FILES},
            }
        )
        sandbox = Sandbox()
        calls.update(validate=0, score=0)
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:  # noqa: BLE001
            original = ("error", type(exc).__name__)
        original_calls = dict(calls)
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=tuple("output/" + name for name in FILES),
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
        calls.update(validate=0, score=0)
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
        assert original_calls == calls, (name, original_calls, calls)
        print(f"{name}: original and ALE match ({migrated})")


def linked_output(base, output, _reference):
    path = output / "results.json"
    target = base / "saved-results.json"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


def missing_output_and_reference(base, _output, reference):
    shutil.rmtree(base)
    (reference / "results.json").unlink()


def as_directory(path):
    path.unlink()
    path.mkdir()


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/aerospace_low_thrust_trajectory/base"]
    assert manifest["artifact_include_files"] == ["output/" + name for name in FILES]
    cases = [
        ("complete submission", lambda b, o, r: None, ("score", 1.0)),
        (
            "changed submission",
            lambda b, o, r: (o / "results.json").write_bytes(b"other"),
            ("score", 0.5),
        ),
        (
            "missing file",
            lambda b, o, r: (o / "tier2_trajectory.npy").unlink(),
            ("score", 0.0),
        ),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "output file is directory",
            lambda b, o, r: as_directory(o / "tier3_control.npy"),
            ("score", 0.0),
        ),
        (
            "missing reference",
            lambda b, o, r: (r / "results.json").unlink(),
            ("error", "EvaluatorReferenceError"),
        ),
        (
            "reference file is directory",
            lambda b, o, r: as_directory(r / "results.json"),
            ("error", "EvaluatorReferenceError"),
        ),
        (
            "invalid reference",
            lambda b, o, r: (r / "results.json").write_bytes(b"bad"),
            ("error", "EvaluatorReferenceError"),
        ),
        (
            "reference checked before output",
            missing_output_and_reference,
            ("error", "EvaluatorReferenceError"),
        ),
        (
            "scorer failure",
            lambda b, o, r: (o / "results.json").write_bytes(b"raise"),
            ("error", "RuntimeError"),
        ),
        ("linked output and unrelated broken link", linked_output, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
