"""Compare the frozen phonon evaluator with separate-verifier evidence capture.

The checks use pinned reference data and host NumPy 2.5.4; the verifier image
uses NumPy 2.4.4. Actual container validation is still required.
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
from types import SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/physical_sciences/phonon_dispersion_thermodynamics"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
sys.path.append(str(Path(os.environ["ALE_V11_SCIENTIFIC_SITE_PACKAGES"]).resolve(strict=True)))
tempfile.tempdir = "/dev/shm"

import numpy as np  # noqa: E402

expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == expected
)
source = source_repo / "tasks/physical_sciences/phonon_dispersion_thermodynamics"
original_scorer = source / "scripts/verify_outputs.py"
migrated_scorer = task / "verify/verify_outputs.py"
assert ast.dump(ast.parse(original_scorer.read_text())) == ast.dump(
    ast.parse(migrated_scorer.read_text())
)
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    if entry["destination"].startswith(("oracle/assets/", "verify/assets/")):
        assert hashlib.sha256((task / entry["destination"]).read_bytes()).hexdigest() == entry.get(
            "output_sha256", entry["sha256"]
        )


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


scorer = load("phonon_original_scorer", original_scorer)
load("verify_outputs", migrated_scorer)
verify = load("phonon_ale_verify", task / "verify/verify.py")
tree = ast.parse((source / "main.py").read_text())
functions = [
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
]
assert len(functions) == 1
functions[0].decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *functions,
    ],
    type_ignores=[],
)
logger = logging.getLogger("phonon_capture_probe")
logger.disabled = True
original = {
    "Path": Path,
    "REQUIRED_FILES": scorer.REQUIRED_FILES,
    "evaluate_output_tree": scorer.evaluate_output_tree,
    "json": json,
    "logger": logger,
    "tempfile": tempfile,
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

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
        process = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        stdout = process.stdout
        if staging and process.returncode == 0:
            payload = json.loads(stdout)
            actual = payload["stage"] if isinstance(payload, dict) else payload
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            if isinstance(payload, dict):
                payload["stage"] = guest
            else:
                payload = guest
            stdout = json.dumps(payload)
        return SimpleNamespace(ok=process.returncode == 0, stdout=stdout, stderr=process.stderr)

    async def download_dir(self, source_path, target):
        shutil.copytree(self.stages.get(source_path, source_path), target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="phonon-capture-") as directory:
        temp = Path(directory)
        base, output, reference = temp / "base", temp / "base/output", temp / "reference"
        shutil.copytree(task / "oracle/assets/reference", output)
        shutil.copytree(task / "verify/assets/reference", reference)
        mutate(temp, base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "remote_output_dir": str(output),
                "reference_dir": str(reference),
            }
        )
        sandbox = Sandbox()
        source_score = (await original["evaluate"](cfg, sandbox))[0]
        verify.OUTPUT, verify.REFERENCE = output, reference
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")

        def live_score():
            verify.main()
            return json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]

        live = live_score()
        if source_score != live or source_score != expected_score:
            raise AssertionError(
                f"{name}: original/live/expected={source_score}/{live}/{expected_score}"
            )
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=tuple(manifest["artifact_include_files"]),
            omit_unreadable_files=manifest.get("artifact_omit_unreadable_files", False),
        )
        shutil.rmtree(base, ignore_errors=True)
        await sink.restore(sandbox)
        restored = live_score()
        print(f"{name}: original/live/restored={source_score}/{live}/{restored}", flush=True)
        if restored != expected_score:
            raise AssertionError(f"{name}: captured evidence changed the score")


def as_directory(path):
    path.unlink()
    path.mkdir()


def numerical_error(_temp, _base, output, _reference):
    path = output / "diatomic_1d.npz"
    with np.load(path, allow_pickle=False) as archive:
        arrays = {key: archive[key] for key in archive.files}
    arrays["omega_optical"][0] += 1.0
    np.savez(path, **arrays)


def linked_output(temp, _base, output, _reference):
    target = temp / "linked-dos.npz"
    (output / "dos.npz").rename(target)
    (output / "dos.npz").symlink_to(target)


def long_result(_temp, _base, output, _reference):
    path = output / "results.json"
    payload = json.loads(path.read_text())
    payload["tier1"]["num_q_points"] = "x" * 70000
    path.write_text(json.dumps(payload))


async def main():
    cases = [
        ("reference", lambda *_: None, 1.0),
        ("numerical mismatch", numerical_error, 0.0),
        ("missing task root", lambda _t, b, _o, _r: shutil.rmtree(b), 0.0),
        ("missing output", lambda _t, _b, o, _r: (o / "results.json").unlink(), 0.0),
        ("directory output", lambda _t, _b, o, _r: as_directory(o / "results.json"), 0.0),
        ("invalid JSON", lambda _t, _b, o, _r: (o / "results.json").write_text("bad"), 0.0),
        ("invalid NPZ", lambda _t, _b, o, _r: (o / "dos.npz").write_bytes(b"bad"), 0.0),
        ("unreadable output", lambda _t, _b, o, _r: (o / "results.json").chmod(0), 0.0),
        ("long invalid value", long_result, 0.0),
        ("missing reference", lambda _t, _b, _o, r: (r / "results.json").unlink(), 0.0),
        ("linked output", linked_output, 1.0),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
