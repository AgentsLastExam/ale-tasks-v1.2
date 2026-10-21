"""Compare v1.1 ZDOCK evaluation with ALE's selected-file capture."""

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
task = repo / "tasks/life_sciences/zdock_hiv_dimer_interface_scoring_v1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/life_sciences/zdock_hiv_dimer_interface_scoring_v1"
scorer_path = source / "scripts/score_zdock_interface.py"
assert scorer_path.read_bytes() == (task / "verify/score_zdock_interface.py").read_bytes()
spec = importlib.util.spec_from_file_location("score_zdock_interface", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules["score_zdock_interface"] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("zdock_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
run = Path(os.environ["ALE_ZDOCK_VALIDATION_RUN"]).resolve(strict=True)
record = json.loads((run / "validation.json").read_text())
assert record["run_id"] == "validate-201f70ea" and len(record["tasks"]) == 1
result = record["tasks"][0]
assert result["passed"] is True and result["oracle"]["rewards"]["overall"] == 1.0
fixture = run / result["oracle"]["episode_id"] / "artifacts/output/zdock_interface_scores.csv"
assert hashlib.sha256(fixture.read_bytes()).hexdigest() == (
    "7bba06d1eebe60020bd4f011b2fcae52f38c0e0b2f1c71502bb884e51a3ae4d1"
)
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
logger = logging.getLogger("zdock_capture_probe")
logger.disabled = True
namespace = {
    "json": json,
    "logger": logger,
    "tempfile": tempfile,
    "Path": Path,
    "OUTPUT_FILENAME": "zdock_interface_scores.csv",
    "evaluate_files": scorer.evaluate_files,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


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

    async def exec(self, argv, **kwargs):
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

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score, includes):
    with tempfile.TemporaryDirectory(prefix="zdock-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output = temp / "base", temp / "base/output"
        output.mkdir(parents=True)
        candidate = output / "zdock_interface_scores.csv"
        reference = temp / "reference.csv"
        shutil.copyfile(fixture, candidate)
        shutil.copyfile(task / "verify/assets/zdock_v4_reference_output.csv", reference)
        mutate(temp, base, output, candidate, reference)
        cfg = SimpleNamespace(
            metadata={"output_file": str(candidate), "reference_file": str(reference)}
        )
        sandbox = Sandbox()
        if name == "scorer exception":

            def failing_scorer(*args, **kwargs):
                raise RuntimeError("simulated scorer failure")

            namespace["evaluate_files"] = verify.evaluate_files = failing_scorer
        else:
            namespace["evaluate_files"] = verify.evaluate_files = scorer.evaluate_files
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=includes)
        shutil.rmtree(base, ignore_errors=True)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists() and not (output / "unrelated").exists()
        verify.OUTPUT, verify.REFERENCE = candidate, reference
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        verify.main()
        migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        assert original == migrated == expected_score, (name, original, migrated)
        if name == "oversized invalid final rank":
            record = json.loads((temp / "verification.json").read_text())
            diagnostic = record["criteria"][0]["raw_value"]
            assert diagnostic["diagnostics_truncated"] is True
            assert diagnostic["failure_count"] == 1
            assert len(diagnostic["failure_sample"][0]) == 512
        print(f"{name}: original and ALE score {expected_score}", flush=True)


def change_rank(_temp, _base, _output, candidate, _reference):
    with candidate.open(newline="") as source_file:
        reader = csv.DictReader(source_file)
        columns, rows = reader.fieldnames, list(reader)
    rows[0]["Final Rank"] = "999"
    with candidate.open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def oversized_invalid_rank(_temp, _base, _output, candidate, _reference):
    with candidate.open(newline="") as source_file:
        reader = csv.DictReader(source_file)
        columns, rows = reader.fieldnames, list(reader)
    rows[0]["Final Rank"] = "not a rank: " + "x" * 70000
    with candidate.open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def directory_output(_temp, _base, _output, candidate, _reference):
    candidate.unlink()
    candidate.mkdir()


def linked_output(temp, _base, output, candidate, _reference):
    target = temp / "linked.csv"
    candidate.rename(target)
    candidate.symlink_to(target)
    (output / "unrelated").symlink_to("missing")


def unrelated_large(_temp, _base, output, _candidate, _reference):
    with (output / "unrelated").open("wb") as file:
        file.truncate(16 * 1024 * 1024)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    includes = tuple(manifest["artifact_include_files"])
    assert includes == ("output/zdock_interface_scores.csv",)
    cases = [
        ("real oracle output", lambda t, b, o, c, r: None, 1.0),
        ("invalid CSV", lambda t, b, o, c, r: c.write_text("invalid"), 0.0),
        ("wrong final rank", change_rank, 0.0),
        ("oversized invalid final rank", oversized_invalid_rank, 0.0),
        ("UTF-8 BOM", lambda t, b, o, c, r: c.write_bytes(b"\xef\xbb\xbf" + c.read_bytes()), 1.0),
        ("missing output file", lambda t, b, o, c, r: c.unlink(), 0.0),
        ("output file is directory", directory_output, 0.0),
        ("missing output directory", lambda t, b, o, c, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda t, b, o, c, r: shutil.rmtree(b), 0.0),
        ("missing reference", lambda t, b, o, c, r: r.unlink(), 0.0),
        ("linked output and unrelated link", linked_output, 1.0),
        ("unrelated large output", unrelated_large, 1.0),
        ("scorer exception", lambda t, b, o, c, r: None, 0.0),
    ]
    for case in cases:
        await check_case(*case, includes)


if __name__ == "__main__":
    asyncio.run(main())
