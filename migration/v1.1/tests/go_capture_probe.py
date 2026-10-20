"""Compare v1.1 Go candidate selection with ALE artifact restoration."""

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
from ale.core.errors import ArtifactTransferError
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/go_game_reconstruction_1"
asset_task = Path(os.environ.get("ALE_GO_ASSET_TASK", task)).resolve(strict=True)
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/computing_math/go_game_reconstruction_1"
scorer_path = task / "verify/verify_sgf.py"
if (source / "scripts/verify_sgf.py").read_bytes() != scorer_path.read_bytes():
    raise ValueError("Go scorer differs from the frozen release")
asset_entries = json.loads((task / "image/asset-sources.json").read_text())["assets"]
for relative in ("verify/assets/ground-truth.sgf", "oracle/assets/reconstructed_game.sgf"):
    matches = [entry for entry in asset_entries if entry["destination"] == relative]
    if len(matches) != 1:
        raise ValueError("Expected exactly one pinned Go asset: " + relative)
    if (
        hashlib.sha256((asset_task / relative).read_bytes()).hexdigest()
        != matches[0]["output_sha256"]
    ):
        raise ValueError("Go asset differs from the pinned release: " + relative)

spec = importlib.util.spec_from_file_location("verify_sgf", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("go_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_run_command", "_parse_json_stdout", "_choose_candidate_path", "evaluate"}
functions = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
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
ast.fix_missing_locations(module)
logger = logging.getLogger("go_capture_probe")
logger.disabled = True
namespace = {
    "json": json,
    "logger": logger,
    "Path": Path,
    "tempfile": tempfile,
    "VERIFY_MODULE": scorer,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self, bin_dir):
        self.bin_dir = bin_dir

    async def exec(self, argv, **kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def run_command(self, command, **kwargs):
        env = dict(os.environ, PATH=str(self.bin_dir) + os.pathsep + os.environ["PATH"])
        process = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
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

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="go-case-") as directory:
        temp = Path(directory)
        bin_dir = temp / "bin"
        bin_dir.mkdir()
        (bin_dir / "python").symlink_to(sys.executable)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "reference.sgf"
        shutil.copyfile(asset_task / "verify/assets/ground-truth.sgf", reference)
        shutil.copyfile(
            asset_task / "oracle/assets/reconstructed_game.sgf",
            output / "reconstructed_game.sgf",
        )
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "preferred_output_path": str(output / "reconstructed_game.sgf"),
                "remote_output_dir": str(output),
                "reference_sgf": str(reference),
            }
        )
        sandbox = Sandbox(bin_dir)
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", include_directories=("output",))
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "output/stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "output/stale.txt").exists()
        old_env = {
            key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.REFERENCE = reference
            verify.main()
            migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_score, (name, original, migrated)
        print(f"{name}: original and ALE scores match ({migrated})")


def rename_preferred(_base, output, _reference):
    (output / "reconstructed_game.sgf").rename(output / "other-name.sgf")


def ambiguous(_base, output, _reference):
    rename_preferred(_base, output, _reference)
    shutil.copyfile(output / "other-name.sgf", output / "second.sgf")


def fallback(_base, output, _reference):
    ambiguous(_base, output, _reference)
    (output / "other-name.sgf").rename(output / "ground-truth.sgf")


def preferred_is_directory(_base, output, _reference):
    (output / "reconstructed_game.sgf").rename(output / "other-name.sgf")
    (output / "reconstructed_game.sgf").mkdir()


def partial_game(_base, output, reference):
    size, moves = scorer.parse_moves(reference)
    game = scorer.sgf.Sgf_game(size=size)
    for color, point in moves[:10]:
        game.extend_main_sequence().set_move(color, point)
    (output / "reconstructed_game.sgf").write_bytes(game.serialise())


def linked_candidate(base, output, _reference):
    path = output / "reconstructed_game.sgf"
    target = base / "saved-game.sgf"
    path.rename(target)
    path.symlink_to(target)


def output_is_file(_base, output, _reference):
    shutil.rmtree(output)
    output.write_text("not a directory")


async def observe_unrelated_capture_error(kind):
    """Record a known capture difference; this does not certify the task."""
    with tempfile.TemporaryDirectory(prefix="go-capture-edge-") as directory:
        temp = Path(directory)
        bin_dir = temp / "bin"
        bin_dir.mkdir()
        (bin_dir / "python").symlink_to(sys.executable)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "reference.sgf"
        shutil.copyfile(asset_task / "verify/assets/ground-truth.sgf", reference)
        shutil.copyfile(
            asset_task / "oracle/assets/reconstructed_game.sgf", output / "reconstructed_game.sgf"
        )
        if kind == "broken link":
            (output / "unrelated").symlink_to("missing")
        elif kind == "FIFO":
            os.mkfifo(output / "unrelated")
        else:
            raise ValueError(kind)
        cfg = SimpleNamespace(
            metadata={
                "preferred_output_path": str(output / "reconstructed_game.sgf"),
                "remote_output_dir": str(output),
                "reference_sgf": str(reference),
            }
        )
        sandbox = Sandbox(bin_dir)
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        assert original == 1.0, (kind, original)
        sink = _Artifacts(temp / "run")
        try:
            await sink.collect(sandbox, str(base), "base", include_directories=("output",))
        except ArtifactTransferError:
            print(f"{kind}: original scores 1.0; ALE capture fails (known difference)")
        else:
            raise AssertionError(f"{kind}: capture no longer fails; update this diagnostic")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/go_game_reconstruction_1/base"]
    assert manifest["artifact_include_directories"] == ["output"]
    cases = [
        ("preferred candidate", lambda b, o, r: None, 1.0),
        ("partial game", partial_game, 0.125),
        ("arbitrary single filename", rename_preferred, 1.0),
        ("ambiguous alternatives", ambiguous, 0.0),
        ("fallback name", fallback, 1.0),
        ("preferred candidate is a directory", preferred_is_directory, 0.0),
        ("linked candidate", linked_candidate, 1.0),
        ("output is a file", output_is_file, 0.0),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0),
        ("missing reference", lambda b, o, r: r.unlink(), 0.0),
        (
            "invalid preferred candidate",
            lambda b, o, r: (o / "reconstructed_game.sgf").write_text("invalid"),
            0.0,
        ),
    ]
    for case in cases:
        await check_case(*case)
    for kind in ("broken link", "FIFO"):
        await observe_unrelated_capture_error(kind)


asyncio.run(main())
