"""Compare v1.1 particle-filter evaluation with ALE artifact capture.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO and stage the pinned task
reference and oracle assets before running. Scratch files are kept in memory.
"""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml

# Optionally reuse an existing scientific environment; do not install packages
# or include the original source checkout on sys.path.
if os.environ.get("ALE_V11_SCIENTIFIC_SITE_PACKAGES"):
    site.addsitedir(os.environ["ALE_V11_SCIENTIFIC_SITE_PACKAGES"])

repo = Path(__file__).resolve().parents[3]
engine = Path(os.environ["ALE_V11_ENGINE_REPO"]).resolve(strict=True)
for package in ("ale-core", "ale-run", "ale-verify"):
    sys.path.insert(0, str(engine / "packages" / package / "src"))
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

task = repo / "tasks/computing_math/particle_filter_nonlinear_tracking"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/computing_math/particle_filter_nonlinear_tracking"
scorer_path = source / "scripts/score_particle_filter_outputs.py"
assert (
    scorer_path.read_bytes()
    == (task / "verify/score_particle_filter_outputs.py").read_bytes()
)
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    if entry["destination"].startswith(("oracle/assets/", "verify/assets/")):
        assert (
            hashlib.sha256((task / entry["destination"]).read_bytes()).hexdigest()
            == entry["sha256"]
        )

spec = importlib.util.spec_from_file_location(
    "score_particle_filter_outputs", scorer_path
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location(
    "particle_filter_verify", task / "verify/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_read_bytes_map", "evaluate"}
nodes = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
]
assert {node.name for node in nodes} == names
for node in nodes:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("particle_filter_capture_probe")
logger.disabled = True
original = {"json": json, "logger": logger, "score_submission": scorer.score_submission}
exec(  # noqa: S102
    compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"),
    original,
)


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
            actual_path = payload["stage"]
            guest_path = "/tmp/" + Path(actual_path).name
            self.stages[guest_path] = actual_path
            payload["stage"] = guest_path
            stdout = json.dumps(payload).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(
            self.stages.get(source_path, source_path), target, dirs_exist_ok=True
        )

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(
        prefix="particle-capture-", dir="/dev/shm"
    ) as directory:
        temp = Path(directory)
        base, output, reference = (
            temp / "base",
            temp / "base/output",
            temp / "reference",
        )
        shutil.copytree(task / "oracle/assets", output)
        shutil.copytree(task / "verify/assets", reference)
        mutate(temp, base, output, reference)
        metadata = {
            "output_files": {
                name: str(output / name)
                for name in (
                    "pf_solver.py",
                    "tier1_results.npz",
                    "tier2_results.npz",
                    "tier3_results.npz",
                    "results.json",
                )
            },
            "reference_files": {
                name: str(reference / name) for name in scorer.REQUIRED_REFERENCE_FILES
            },
        }
        sandbox = Sandbox()
        try:
            source_result = (
                "score",
                (
                    await original["evaluate"](
                        SimpleNamespace(metadata=metadata), sandbox
                    )
                )[0],
            )
        except Exception as exc:  # noqa: BLE001
            source_result = (
                "error",
                type(exc).__name__,
                Path(exc.filename).name if getattr(exc, "filename", None) else "",
            )

        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=tuple(manifest["artifact_include_files"]),
            preserve_file_directories=manifest["artifact_preserve_file_directories"],
        )
        shutil.rmtree(base, ignore_errors=True)
        await sink.restore(sandbox)
        verify.OUTPUT, verify.REFERENCE = output, reference
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        try:
            verify.main()
            migrated = (
                "score",
                json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
            )
        except Exception as exc:  # noqa: BLE001
            migrated = (
                "error",
                type(exc).__name__,
                Path(exc.filename).name if getattr(exc, "filename", None) else "",
            )
        print(f"{name}: original={source_result}, ALE={migrated}", flush=True)
        return source_result == migrated == expected_outcome


def as_directory(parent, name):
    path = parent / name
    path.unlink()
    path.mkdir()


def no_tier3(_temp, _base, output, _reference):
    path = output / "results.json"
    data = json.loads(path.read_text())
    del data["tier3"]
    (output / "tier3_results.npz").unlink()
    path.write_text(json.dumps(data))


def linked_output(temp, _base, output, _reference):
    target = temp / "linked_results.json"
    (output / "results.json").rename(target)
    (output / "results.json").symlink_to(target)
    (output / "unselected").symlink_to("missing")


async def main():
    cases = [
        ("reference output", lambda t, b, o, r: None, ("score", 1.0)),
        ("tier 3 missing", no_tier3, ("score", 0.5)),
        (
            "invalid JSON",
            lambda t, b, o, r: (o / "results.json").write_bytes(b"invalid"),
            ("score", 0.0),
        ),
        (
            "invalid optional tier",
            lambda t, b, o, r: (o / "tier3_results.npz").write_bytes(b"invalid"),
            ("score", 0.0),
        ),
        (
            "missing solver",
            lambda t, b, o, r: (o / "pf_solver.py").unlink(),
            ("score", 0.0),
        ),
        ("missing output", lambda t, b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda t, b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing reference",
            lambda t, b, o, r: (r / "tier2_results.npz").unlink(),
            ("score", 0.0),
        ),
        (
            "results is a directory",
            lambda t, b, o, r: as_directory(o, "results.json"),
            ("error", "IsADirectoryError", "results.json"),
        ),
        (
            "optional tier is a directory",
            lambda t, b, o, r: as_directory(o, "tier3_results.npz"),
            ("error", "IsADirectoryError", "tier3_results.npz"),
        ),
        (
            "reference is a directory",
            lambda t, b, o, r: as_directory(r, "tier3_results.npz"),
            ("error", "IsADirectoryError", "tier3_results.npz"),
        ),
        (
            "two output directories",
            lambda t, b, o, r: (
                as_directory(o, "tier3_results.npz"),
                as_directory(o, "results.json"),
            ),
            ("error", "IsADirectoryError", "tier3_results.npz"),
        ),
        ("linked results", linked_output, ("score", 1.0)),
    ]
    results = [await check_case(*case) for case in cases]
    if not all(results):
        raise AssertionError(
            f"{results.count(False)} particle-filter comparisons differed"
        )


if __name__ == "__main__":
    asyncio.run(main())
