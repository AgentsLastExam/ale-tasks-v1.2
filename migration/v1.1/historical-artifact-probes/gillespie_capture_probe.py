"""Compare v1.1 Gillespie scoring with ALE's shared verifier and capture.

The pinned tier 1/2 files and generated tier 3/source exercise scoring gates;
they do not demonstrate that the synthetic oracle simulates the network.
This host-level check does not replace the queued Docker validation.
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
task = repo / "tasks/physical_sciences/gillespie_gene_regulatory_network"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
asset_task = (
    Path(os.environ["ALE_V11_STAGED_TASKS_REPO"]).resolve(strict=True)
    / "tasks/physical_sciences/gillespie_gene_regulatory_network"
)
tempfile.tempdir = "/dev/shm"
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
assert (
    subprocess.check_output(["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True).strip()
    == expected
)
source = source_repo / "tasks/physical_sciences/gillespie_gene_regulatory_network"
assert (source / "scripts/score_outputs.py").read_bytes() == (
    task / "verify/score_outputs.py"
).read_bytes()
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    if entry["destination"].startswith(("oracle/assets/", "verify/assets/")):
        digest = hashlib.sha256((asset_task / entry["destination"]).read_bytes()).hexdigest()
        assert digest == entry["output_sha256"]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


load("score_outputs", task / "verify/score_outputs.py")
verify = load("gillespie_ale_verify", task / "verify/verify.py")
tree = ast.parse((source / "main.py").read_text())
nodes = [
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
]
assert len(nodes) == 1
nodes[0].decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("gillespie_capture_probe")
logger.disabled = True
original = {
    "Path": Path,
    "SCRIPTS_DIR": source / "scripts",
    "asyncio": asyncio,
    "json": json,
    "logger": logger,
    "subprocess": subprocess,
    "sys": sys,
    "tempfile": tempfile,
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)

# Regenerate, rather than trust, the two derived probe files in the old staging area.
materializer = ast.parse((task / "image/materialize_assets.py").read_text())
probe_nodes = [
    node
    for node in materializer.body
    if isinstance(node, ast.FunctionDef) and node.name == "scoring_probe"
]
assert len(probe_nodes) == 1
probe_module = ast.Module(body=probe_nodes, type_ignores=[])
probe_globals = {"Path": Path, "json": json, "subprocess": subprocess}
exec(
    compile(
        ast.fix_missing_locations(probe_module), str(task / "image/materialize_assets.py"), "exec"
    ),
    probe_globals,
)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def read_file(self, path):
        # computer.interface.generic.read_text decodes read_bytes as strict UTF-8.
        return Path(path).read_bytes().decode("utf-8")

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
            actual = json.loads(stdout)
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            stdout = json.dumps(guest).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(self.stages.get(source_path, source_path), target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(oracle, name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="gillespie-capture-") as directory:
        temp = Path(directory)
        base, output, reference = temp / "base", temp / "base/output", temp / "reference"
        shutil.copytree(oracle, output)
        shutil.copytree(asset_task / "verify/assets", reference)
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
        if source_score != live or abs(source_score - expected_score) > 1e-12:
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
        if abs(restored - expected_score) > 1e-12:
            raise AssertionError(f"{name}: captured evidence changed the score")


def as_directory(path):
    path.unlink()
    path.mkdir()


def partial_solver(_temp, _base, output, _reference):
    path = output / "gillespie_solver.py"
    path.write_text(path.read_text().replace("default_rng", "other_generator"))


def linked_output(temp, _base, output, _reference):
    target = temp / "linked-tier3.json"
    (output / "tier3_results.json").rename(target)
    (output / "tier3_results.json").symlink_to(target)


async def main():
    with tempfile.TemporaryDirectory(prefix="gillespie-regenerate-") as directory:
        staging = Path(directory)
        shutil.copytree(asset_task / "verify/assets", staging / "verify/assets")
        (staging / "oracle/assets").mkdir(parents=True)
        for name in ("tier1_results.json", "tier2_results.json"):
            shutil.copy2(asset_task / "oracle/assets" / name, staging / "oracle/assets" / name)
        probe_globals["scoring_probe"](task, staging)
        cases = [
            ("synthetic oracle", lambda *_: None, 1.0),
            ("partial solver", partial_solver, 0.99),
            ("missing task root", lambda _t, b, _o, _r: shutil.rmtree(b), 0.0),
            ("missing tier 3", lambda _t, _b, o, _r: (o / "tier3_results.json").unlink(), 0.0),
            ("directory output", lambda _t, _b, o, _r: as_directory(o / "tier3_results.json"), 0.0),
            (
                "invalid JSON",
                lambda _t, _b, o, _r: (o / "tier3_results.json").write_text("bad"),
                0.0,
            ),
            (
                "invalid UTF-8",
                lambda _t, _b, o, _r: (o / "gillespie_solver.py").write_bytes(b"\xff"),
                0.0,
            ),
            ("missing reference", lambda _t, _b, _o, r: (r / "tier1_results.json").unlink(), 0.0),
            ("linked output", linked_output, 1.0),
        ]
        for case in cases:
            await check_case(staging / "oracle/assets", *case)


if __name__ == "__main__":
    asyncio.run(main())
