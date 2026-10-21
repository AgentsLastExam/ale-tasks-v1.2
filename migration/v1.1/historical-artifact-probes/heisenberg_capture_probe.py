"""Compare the frozen Heisenberg evaluator, shared verifier and captured evidence.

This uses real pinned reference data and a host NumPy installation. It is not
an end-to-end container test; the Task's Docker image pins NumPy 2.2.6.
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
task = repo / "tasks/physical_sciences/exact_diag_heisenberg_j1j2"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
scientific_site = Path(os.environ["ALE_V11_SCIENTIFIC_SITE_PACKAGES"]).resolve(strict=True)
sys.path.append(str(scientific_site))
tempfile.tempdir = "/dev/shm"

expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == expected
)
source = source_repo / "tasks/physical_sciences/exact_diag_heisenberg_j1j2"
scorer_path = source / "scripts/verify_outputs.py"
assert scorer_path.read_bytes() == (task / "verify/verify_outputs.py").read_bytes()
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    if entry["destination"].startswith(("oracle/assets/", "verify/assets/")):
        assert hashlib.sha256((task / entry["destination"]).read_bytes()).hexdigest() == entry.get(
            "output_sha256", entry["sha256"]
        )

spec = importlib.util.spec_from_file_location("verify_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("heisenberg_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_write_remote_file_to_local", "evaluate"}
functions = [
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name in names
]
assert {node.name for node in functions} == names
for node in functions:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *functions,
    ],
    type_ignores=[],
)
logger = logging.getLogger("heisenberg_capture_probe")
logger.disabled = True
original = {
    "Path": Path,
    "TASK_NAME": "heisenberg",
    "logger": logger,
    "tempfile": tempfile,
    "score_submission": scorer.score_submission,
    "_log_score": lambda _score: None,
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
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        if staging and process.returncode == 0:
            payload = json.loads(stdout)
            actual = payload["stage"] if isinstance(payload, dict) else payload
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            if isinstance(payload, dict):
                payload["stage"] = guest
            else:
                payload = guest
            stdout = json.dumps(payload).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(self.stages.get(source_path, source_path), target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="heisenberg-capture-") as directory:
        temp = Path(directory)
        base, output, assets = temp / "base", temp / "base/output", temp / "assets"
        shutil.copytree(task / "oracle/assets", output)
        shutil.copytree(task / "verify/assets", assets)
        reference, metadata = (
            assets / "reference_outputs",
            assets / "metadata/verification_targets.json",
        )
        mutate(temp, base, output, reference, metadata)
        cfg = SimpleNamespace(
            metadata={
                "output_ground_state": str(output / "ground_state.npz"),
                "output_correlations": str(output / "correlations.npz"),
                "output_dynamical_sf": str(output / "dynamical_sf.npz"),
                "output_results": str(output / "results.json"),
                "reference_outputs_dir": str(reference),
                "verification_metadata_file": str(metadata),
            }
        )
        sandbox = Sandbox()
        source_score = (await original["evaluate"](cfg, sandbox))[0]
        verify.OUTPUT, verify.REFERENCE, verify.METADATA = output, reference, metadata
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
            sandbox, str(base), "base", includes=tuple(manifest["artifact_include_files"])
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


def partial_tier3(_temp, _base, output, _reference, _metadata):
    path = output / "results.json"
    result = json.loads(path.read_text())
    result["tier3"]["num_lanczos_steps"] = 1
    path.write_text(json.dumps(result))


def linked_ground_state(temp, _base, output, _reference, _metadata):
    target = temp / "linked-ground-state.npz"
    (output / "ground_state.npz").rename(target)
    (output / "ground_state.npz").symlink_to(target)


async def main():
    cases = [
        ("reference", lambda *_: None, 1.0),
        ("partial tier 3", partial_tier3, 2.0 / 3.0),
        ("missing task root", lambda _t, b, _o, _r, _m: shutil.rmtree(b), 0.0),
        ("missing output", lambda _t, _b, o, _r, _m: (o / "results.json").unlink(), 0.0),
        ("directory output", lambda _t, _b, o, _r, _m: as_directory(o / "results.json"), 0.0),
        ("invalid JSON", lambda _t, _b, o, _r, _m: (o / "results.json").write_text("bad"), 0.0),
        (
            "invalid NPZ",
            lambda _t, _b, o, _r, _m: (o / "ground_state.npz").write_bytes(b"bad"),
            0.0,
        ),
        ("missing reference", lambda _t, _b, _o, r, _m: (r / "results.json").unlink(), 0.0),
        ("missing metadata", lambda _t, _b, _o, _r, m: m.unlink(), 1.0),
        ("metadata directory", lambda _t, _b, _o, _r, m: as_directory(m), 0.0),
        ("linked output", linked_ground_state, 1.0),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
