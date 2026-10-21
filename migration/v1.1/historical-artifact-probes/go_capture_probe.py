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

from ale.core.sandbox import OperatingSystem
from ale.core.taskspec import ArtifactRegularFiles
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
exec(compile(module, str(source / "main.py"), "exec"), namespace)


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
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=("output/reconstructed_game.sgf",),
            preserve_file_directories=True,
            omit_unreadable_files=True,
            regular_files=(
                ArtifactRegularFiles(
                    path="output", pattern="*.sgf", follow_symlinks=True, unreadable="empty"
                ),
            ),
        )
        private = base / "private"
        if private.is_dir():
            private.chmod(0o700)
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "output/stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "output/stale.txt").exists()
        old_env = {
            key: os.environ.get(key)
            for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH", "ALE_ARTIFACT_SNAPSHOT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            os.environ["ALE_ARTIFACT_SNAPSHOT_PATH"] = str(sink.root / "snapshot.json")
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


def linked_fallback(base, output, _reference):
    original = output / "reconstructed_game.sgf"
    target = base / "saved-game.sgf"
    original.rename(target)
    (output / "alternative.sgf").symlink_to(target)


def linked_output_directory(base, output, _reference):
    target = base / "saved-output"
    output.rename(target)
    output.symlink_to(target, target_is_directory=True)


def unrelated_special(_base, output, _reference):
    os.mkfifo(output / "unrelated.sgf")


def unrelated_broken_sgf(_base, output, _reference):
    (output / "unrelated.sgf").symlink_to("missing")


def linked_to_inaccessible_directory(_base, output, reference):
    private = reference.parent / "private"
    private.mkdir()
    (private / "file.sgf").write_text("private")
    (output / "unrelated.sgf").symlink_to(private / "file.sgf")
    private.chmod(0)


def inaccessible_with_only_fallback(base, output, reference):
    (output / "reconstructed_game.sgf").rename(output / "ground-truth.sgf")
    linked_to_inaccessible_directory(base, output, reference)


def two_fallbacks_with_priority(_base, output, reference):
    (output / "reconstructed_game.sgf").rename(output / "blank_19x19.sgf")
    size, moves = scorer.parse_moves(reference)
    game = scorer.sgf.Sgf_game(size=size)
    for color, point in moves[:10]:
        game.extend_main_sequence().set_move(color, point)
    (output / "ground-truth.sgf").write_bytes(game.serialise())


def fallback_with_unreadable_other(_base, output, reference):
    (output / "reconstructed_game.sgf").rename(output / "ground-truth.sgf")
    shutil.copyfile(reference, output / "other.sgf")
    (output / "other.sgf").chmod(0)


def dot_filename(_base, output, _reference):
    (output / "reconstructed_game.sgf").rename(output / ".candidate.sgf")


def directory_not_candidate(_base, output, _reference):
    (output / "reconstructed_game.sgf").rename(output / "candidate.sgf")
    (output / "directory.sgf").mkdir()


def fifo_preferred_with_fallback(_base, output, _reference):
    (output / "reconstructed_game.sgf").rename(output / "ground-truth.sgf")
    os.mkfifo(output / "reconstructed_game.sgf")


def unreadable_preferred(_base, output, _reference):
    (output / "reconstructed_game.sgf").chmod(0)


def unreadable_preferred_with_fallback(base, output, reference):
    unreadable_preferred(base, output, reference)
    shutil.copyfile(reference, output / "alternative.sgf")


def unreadable_fallback(_base, output, _reference):
    preferred = output / "reconstructed_game.sgf"
    preferred.rename(output / "alternative.sgf")
    (output / "alternative.sgf").chmod(0)


def unreadable_unselected(_base, output, _reference):
    alternative = output / "alternative.sgf"
    shutil.copyfile(output / "reconstructed_game.sgf", alternative)
    alternative.chmod(0)


def unreadable_ambiguous(base, output, reference):
    unreadable_fallback(base, output, reference)
    shutil.copyfile(reference, output / "second.sgf")


def output_is_file(_base, output, _reference):
    shutil.rmtree(output)
    output.write_text("not a directory")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/go_game_reconstruction_1/base"]
    assert manifest["artifact_include_files"] == ["output/reconstructed_game.sgf"]
    assert manifest["artifact_preserve_file_directories"] is True
    assert manifest["artifact_omit_unreadable_files"] is True
    assert manifest["artifact_include_regular_files"] == [
        {"path": "output", "pattern": "*.sgf", "follow_symlinks": True, "unreadable": "empty"}
    ]
    cases = [
        ("preferred candidate", lambda b, o, r: None, 1.0),
        (
            "unrelated broken link",
            lambda b, o, r: (o / "unrelated").symlink_to("missing"),
            1.0,
        ),
        ("partial game", partial_game, 0.125),
        ("arbitrary single filename", rename_preferred, 1.0),
        ("ambiguous alternatives", ambiguous, 0.0),
        ("fallback name", fallback, 1.0),
        ("two fallbacks use priority", two_fallbacks_with_priority, 0.125),
        ("fallback with unreadable other", fallback_with_unreadable_other, 1.0),
        ("hidden filename", dot_filename, 1.0),
        ("directory is not a candidate", directory_not_candidate, 1.0),
        ("FIFO preferred with fallback", fifo_preferred_with_fallback, 1.0),
        ("preferred candidate is a directory", preferred_is_directory, 0.0),
        ("linked candidate", linked_candidate, 1.0),
        ("linked fallback", linked_fallback, 1.0),
        ("linked output directory", linked_output_directory, 1.0),
        ("unrelated special file", unrelated_special, 1.0),
        ("unrelated broken SGF", unrelated_broken_sgf, 1.0),
        ("unreadable preferred", unreadable_preferred, 0.0),
        ("unreadable preferred with fallback", unreadable_preferred_with_fallback, 0.0),
        ("unreadable fallback", unreadable_fallback, 0.0),
        ("unreadable unselected", unreadable_unselected, 1.0),
        ("unreadable ambiguous", unreadable_ambiguous, 0.0),
        ("unresolved link with preferred candidate", linked_to_inaccessible_directory, 1.0),
        ("unresolved link with fallback candidate", inaccessible_with_only_fallback, 0.0),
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
    check_snapshot_contract()


def check_snapshot_contract():
    with tempfile.TemporaryDirectory(prefix="go-snapshot-contract-") as directory:
        temp = Path(directory)
        output = temp / "base/output"
        output.mkdir(parents=True)
        snapshot_path = temp / "snapshot.json"
        entry = {
            "source": str(output.parent),
            "kind": "directory",
            "include_files": ["output/reconstructed_game.sgf"],
            "preserve_file_directories": True,
            "omit_unreadable_files": True,
            "regular_files": [
                {
                    "path": "output",
                    "recursive": False,
                    "pattern": "*.sgf",
                    "follow_symlinks": True,
                    "unreadable": "empty",
                }
            ],
            "unresolved_symlink_targets": ["output/unrelated.sgf"],
        }
        old_output = verify.OUTPUT
        old_path = os.environ.get("ALE_ARTIFACT_SNAPSHOT_PATH")
        try:
            verify.OUTPUT = output
            os.environ.pop("ALE_ARTIFACT_SNAPSHOT_PATH", None)
            try:
                verify.unresolved_sgf_links()
            except RuntimeError:
                pass
            else:
                raise AssertionError("missing snapshot was accepted")

            os.environ["ALE_ARTIFACT_SNAPSHOT_PATH"] = str(snapshot_path)
            valid = {"schema_version": 1, "entries": [entry]}
            snapshot_path.write_text(json.dumps(valid))
            assert verify.unresolved_sgf_links() is True
            (output / "ground-truth.sgf").write_text("fallback")
            assert verify.candidate_path(True) is None
            (output / "reconstructed_game.sgf").write_text("preferred")
            assert verify.candidate_path(True) == output / "reconstructed_game.sgf"

            invalid = []
            for change in ("schema", "source", "selection", "link", "duplicate"):
                record = json.loads(json.dumps(valid))
                if change == "schema":
                    record["schema_version"] = 2
                elif change == "source":
                    record["entries"][0]["source"] = "/other"
                elif change == "selection":
                    record["entries"][0]["regular_files"][0]["follow_symlinks"] = False
                elif change == "link":
                    record["entries"][0]["unresolved_symlink_targets"] = ["output/../bad.sgf"]
                else:
                    record["entries"][0]["unresolved_symlink_targets"] *= 2
                invalid.append(record)
            for record in invalid:
                snapshot_path.write_text(json.dumps(record))
                try:
                    verify.unresolved_sgf_links()
                except ValueError:
                    pass
                else:
                    raise AssertionError("invalid snapshot was accepted")
        finally:
            verify.OUTPUT = old_output
            if old_path is None:
                os.environ.pop("ALE_ARTIFACT_SNAPSHOT_PATH", None)
            else:
                os.environ["ALE_ARTIFACT_SNAPSHOT_PATH"] = old_path
        print("missing and malformed artifact snapshots are rejected")


asyncio.run(main())
