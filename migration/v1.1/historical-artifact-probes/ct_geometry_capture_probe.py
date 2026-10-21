"""Compare v1.1 CT geometry scoring and ALE separate-verifier capture."""

import ast
import asyncio
import importlib.util
import io
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts
from skimage.metrics import structural_similarity as ssim

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/health_medicine/ct_geometry_calibration_catphan"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/health_medicine/ct_geometry_calibration_catphan"

spec = importlib.util.spec_from_file_location(
    "ct_geometry_verify", task / "verify/verify.py"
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
thresholds = [
    node
    for node in tree.body
    if isinstance(node, ast.Assign)
    and any(
        isinstance(target, ast.Name)
        and target.id in {"SSIM_THRESHOLD", "MSE_THRESHOLD"}
        for target in node.targets
    )
]
assert len(thresholds) == 2
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        *thresholds,
        entry,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("ct_geometry_capture_probe")
logger.disabled = True
namespace = {"io": io, "logger": logger, "np": np, "ssim": ssim}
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

    async def read_bytes(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(prefix="ct-geometry-case-") as directory:
        temp = Path(directory)
        base = temp / "instance_1"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "reference_image.npy"
        reference_array = np.linspace(0, 1, 256, dtype=np.float32).reshape(16, 16)
        np.save(reference, reference_array)
        np.save(
            output / "reconstructed_calibrated.npy", reference_array + np.float32(0.001)
        )
        (output / "geometry_calibrated.json").write_text("{}")
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_npy": str(output / "reconstructed_calibrated.npy"),
                "output_json": str(output / "geometry_calibrated.json"),
                "reference_npy": str(reference),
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
            includes=(
                "output/reconstructed_calibrated.npy",
                "output/geometry_calibrated.json",
            ),
            preserve_file_directories=True,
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


def identical_output(_base, output, reference):
    shutil.copyfile(reference, output / "reconstructed_calibrated.npy")


def excessive_error(_base, output, reference):
    np.save(
        output / "reconstructed_calibrated.npy", np.load(reference) + np.float32(0.003)
    )


def as_directory(path):
    path.unlink()
    path.mkdir()


def linked_output(base, output, _reference):
    path = output / "reconstructed_calibrated.npy"
    target = base / "saved-reconstruction.npy"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == [
        "/home/user/ct_geometry_calibration_catphan/instance_1"
    ]
    assert manifest["artifact_include_files"] == [
        "output/reconstructed_calibrated.npy",
        "output/geometry_calibrated.json",
    ]
    assert manifest["artifact_preserve_file_directories"] is True
    cases = [
        ("valid reconstruction", lambda b, o, r: None, ("score", 1.0)),
        ("identical reconstruction", identical_output, ("score", 0.0)),
        ("MSE above threshold", excessive_error, ("score", 0.0)),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing NPY",
            lambda b, o, r: (o / "reconstructed_calibrated.npy").unlink(),
            ("score", 0.0),
        ),
        (
            "missing JSON",
            lambda b, o, r: (o / "geometry_calibrated.json").unlink(),
            ("score", 0.0),
        ),
        ("missing reference", lambda b, o, r: r.unlink(), ("error", "RuntimeError")),
        (
            "empty NPY",
            lambda b, o, r: (o / "reconstructed_calibrated.npy").write_bytes(b""),
            ("score", 0.0),
        ),
        ("empty reference", lambda b, o, r: r.write_bytes(b""), ("score", 0.0)),
        (
            "invalid NPY",
            lambda b, o, r: (o / "reconstructed_calibrated.npy").write_bytes(
                b"invalid"
            ),
            ("error", "ValueError"),
        ),
        (
            "invalid JSON still counts as present",
            lambda b, o, r: (o / "geometry_calibrated.json").write_text("invalid"),
            ("score", 1.0),
        ),
        (
            "NPY is a directory",
            lambda b, o, r: as_directory(o / "reconstructed_calibrated.npy"),
            ("error", "IsADirectoryError"),
        ),
        (
            "JSON is a directory",
            lambda b, o, r: as_directory(o / "geometry_calibrated.json"),
            ("score", 1.0),
        ),
        ("linked NPY and unrelated broken link", linked_output, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
