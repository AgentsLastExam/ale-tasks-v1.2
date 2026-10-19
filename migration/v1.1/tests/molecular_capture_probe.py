"""Compare v1.1 molecular scoring with ALE's selected-artifact path."""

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
task = repo / "tasks/physical_sciences/molecular_structure_plausibility"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/physical_sciences/molecular_structure_plausibility"
original_scorer = source / "scripts/score_molecular_structure_plausibility.py"
migrated_scorer = task / "verify/score_molecular_structure_plausibility.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Molecular scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location(
    "score_molecular_structure_plausibility", migrated_scorer
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("molecular_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

# Load the original evaluation entry point with its unchanged body. Its CUA
# decorator and task registration are unnecessary for a local session probe.
tree = ast.parse((source / "main.py").read_text())
entry = next(
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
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
logger = logging.getLogger("molecular_probe")
logger.disabled = True
namespace = {
    "Path": Path,
    "tempfile": tempfile,
    "evaluate_files": scorer.evaluate_files,
    "logger": logger,
    "json": json,
}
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

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def list_dir(self, path):
        return [entry.name for entry in Path(path).iterdir()]


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="molecular-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        inputs = base / "input/xyz_files"
        inputs.mkdir(parents=True)
        output = base / "output/problematic_structures.txt"
        output.parent.mkdir()
        output.write_text("a.xyz\nb.xyz\n")
        for filename in ("a.xyz", "b.xyz", "c.xyz"):
            (inputs / filename).write_text("molecule")
        reference = temp / "assets/answer_key.txt"
        reference.parent.mkdir()
        reference.write_text("a.xyz\nb.xyz\n")
        mutate(base, inputs, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "output_file": str(output),
                "reference_file": str(reference),
                "input_xyz_dir": str(inputs),
            }
        )
        sandbox = Sandbox()
        old_score = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=("output/problematic_structures.txt",)
        )
        old_cwd = Path.cwd()
        old_env = {
            name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.chdir(temp)
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.ROOT = base
            verify.main()
            new_score = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        finally:
            os.chdir(old_cwd)
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert old_score == new_score == expected_score, (name, old_score, new_score)
        print(f"{name}: original and ALE scores match ({new_score})")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/molecular_structure_plausibility/base"]
    assert manifest["artifact_include_files"] == ["output/problematic_structures.txt"]
    cases = [
        ("valid", lambda b, i, o, r: None, 1.0),
        ("partial", lambda b, i, o, r: o.write_text("a.xyz\n"), 0.5),
        ("unknown filename", lambda b, i, o, r: o.write_text("unknown.xyz\n"), 0.0),
        ("missing output directory", lambda b, i, o, r: shutil.rmtree(o.parent), 0.0),
        ("missing task root", lambda b, i, o, r: shutil.rmtree(b), 0.0),
        ("missing reference", lambda b, i, o, r: r.unlink(), 0.0),
        ("missing input directory", lambda b, i, o, r: shutil.rmtree(i), 0.0),
        ("input directory named .xyz", lambda b, i, o, r: (i / "bad.xyz").mkdir(), 0.0),
        ("dangling input link", lambda b, i, o, r: (i / "bad.xyz").symlink_to("missing"), 0.0),
        ("linked output", lambda b, i, o, r: (o.unlink(), o.symlink_to(r)), 1.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
