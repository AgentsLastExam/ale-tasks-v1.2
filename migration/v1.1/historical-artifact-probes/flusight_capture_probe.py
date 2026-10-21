"""Replay full and historical partial forecasts through v1.1 and ALE capture."""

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
task = repo / "tasks/health_medicine/flusight_offline_hosp_forecast_2024_12_14"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/health_medicine/flusight_offline_hosp_forecast_2024_12_14"
scorer_path = source / "scripts/score_outputs.py"
assert scorer_path.read_bytes() == (task / "verify/score_outputs.py").read_bytes()
spec = importlib.util.spec_from_file_location("score_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules["score_outputs"] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("flusight_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
run = Path(os.environ["ALE_FLUSIGHT_VALIDATION_RUN"]).resolve(strict=True)
record = json.loads((run / "validation.json").read_text())
assert record["run_id"] == "validate-a67aa871" and len(record["tasks"]) == 1
result = record["tasks"][0]
assert result["passed"] is True and result["oracle"]["rewards"]["overall"] == 1.0
fixture = run / result["oracle"]["episode_id"] / "artifacts/output/submission.csv"
assert hashlib.sha256(fixture.read_bytes()).hexdigest() == (
    "ef2b33acdc61e064f5134866c6c886ca4814d66fa4b2401c99741b0046de9591"
)
historical = Path(os.environ["ALE_FLUSIGHT_HISTORICAL_OUTPUT"]).resolve(strict=True)
assert hashlib.sha256(historical.read_bytes()).hexdigest() == (
    "7d20943449f988b473899d7f6945b6a36a6fb9699f68c0481dd998e072114dc4"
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
logger = logging.getLogger("flusight_capture_probe")
logger.disabled = True
namespace = {
    "json": json,
    "logger": logger,
    "tempfile": tempfile,
    "Path": Path,
    "score_submission_bundle": scorer.score_submission_bundle,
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
    with tempfile.TemporaryDirectory(prefix="flusight-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output = temp / "base", temp / "base/output"
        reference = temp / "reference"
        output.mkdir(parents=True)
        shutil.copytree(task / "verify/assets", reference)
        candidate = output / "submission.csv"
        shutil.copyfile(fixture, candidate)
        mutate(temp, base, output, candidate, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_submission": str(candidate),
                "evaluator_script": str(reference / "evaluator_only/evaluate_submission.py"),
                "truth_file": str(reference / "evaluator_only/ground_truth_future_weeks.csv"),
                "scoring_baseline_file": str(reference / "scoring_baseline.json"),
            }
        )
        sandbox = Sandbox()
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
        print(f"{name}: original and ALE score {expected_score}", flush=True)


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


def invalid_baseline(_temp, _base, _output, _candidate, reference):
    path = reference / "scoring_baseline.json"
    data = json.loads(path.read_text())
    data["naive_baseline_metrics"]["primary_metric_mean_wis_95_excluding_us"] = 0
    path.write_text(json.dumps(data))


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    includes = tuple(manifest["artifact_include_files"])
    assert includes == ("output/submission.csv",)
    cases = [
        ("real oracle output", lambda t, b, o, c, r: None, 1.0),
        (
            "historical partial forecast",
            lambda t, b, o, c, r: shutil.copyfile(historical, c),
            0.6895546319022189,
        ),
        ("invalid CSV", lambda t, b, o, c, r: c.write_text("invalid"), 0.0),
        ("UTF-8 BOM", lambda t, b, o, c, r: c.write_bytes(b"\xef\xbb\xbf" + c.read_bytes()), 0.0),
        ("missing submission", lambda t, b, o, c, r: c.unlink(), 0.0),
        ("submission is directory", directory_output, 0.0),
        ("missing output directory", lambda t, b, o, c, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda t, b, o, c, r: shutil.rmtree(b), 0.0),
        (
            "missing truth",
            lambda t, b, o, c, r: (r / "evaluator_only/ground_truth_future_weeks.csv").unlink(),
            0.0,
        ),
        ("invalid baseline", invalid_baseline, 0.0),
        ("linked output and unrelated link", linked_output, 1.0),
        ("unrelated large output", unrelated_large, 1.0),
    ]
    for case in cases:
        await check_case(*case, includes)


if __name__ == "__main__":
    asyncio.run(main())
