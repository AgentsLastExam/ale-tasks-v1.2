"""Compare the frozen Atwood evaluator with ALE selected-file capture.

The positive fixture is a pinned prior oracle result, not a fresh analysis or
container run. All temporary artifacts and scorer executions stay in tmpfs.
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
task = repo / "tasks/social_sciences/atwood_2022_measles_vaccine_reproduction"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/social_sciences/atwood_2022_measles_vaccine_reproduction"
scorer_path = source / "scripts/score_outputs.py"
assert scorer_path.read_bytes() == (task / "verify/score_outputs.py").read_bytes()
spec = importlib.util.spec_from_file_location("score_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules["score_outputs"] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("atwood_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
run = Path(os.environ["ALE_ATWOOD_VALIDATION_RUN"]).resolve(strict=True)
record = json.loads((run / "validation.json").read_text())
assert record["run_id"] == "validate-272bba91" and len(record["tasks"]) == 1
result = record["tasks"][0]
assert result["passed"] is True and result["oracle"]["rewards"]["overall"] == 1.0
fixture = run / result["oracle"]["episode_id"] / "artifacts/output"
digest = hashlib.sha256()
for name in sorted(scorer.REQUIRED_FILES):
    digest.update(name.encode() + b"\0" + hashlib.sha256((fixture / name).read_bytes()).digest())
assert digest.hexdigest() == "78fe6969a2080117a8d7e36f270e0a8bd7915f7227d50c3e186c7d412ee48c7d"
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
logger = logging.getLogger("atwood_capture_probe")
logger.disabled = True
namespace = {"json": json, "logger": logger, "SCORE_SCRIPT": scorer_path.read_text()}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.interface = self
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, text):
        Path(path).write_text(text)

    async def run_command(self, command):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
            "return_code": process.returncode,
        }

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
    with tempfile.TemporaryDirectory(prefix="atwood-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output = temp / "base", temp / "base/output"
        hidden = temp / "reference/hidden_gold"
        output.mkdir(parents=True)
        hidden.mkdir(parents=True)
        for filename in scorer.REQUIRED_FILES:
            shutil.copyfile(fixture / filename, output / filename)
        for filename in ("gold_paper_coefficients.json", "gold_verdict.json"):
            shutil.copyfile(task / "verify/assets" / filename, hidden / filename)
        mutate(temp, base, output, hidden)
        cfg = SimpleNamespace(
            metadata={
                "reference_dir": str(hidden.parent),
                "hidden_gold_dir": str(hidden),
                "eval_tmp_dir": str(temp / "eval"),
                "remote_output_dir": str(output),
            }
        )
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=includes)
        shutil.rmtree(base, ignore_errors=True)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists()
        assert not (output / "unrelated").exists()
        verify.OUTPUT, verify.REFERENCE = output, hidden
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        verify.main()
        migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        assert original == migrated == expected_score, (name, original, migrated)
        print(f"{name}: original and ALE score {expected_score}", flush=True)


def directory_output(_temp, _base, output, _hidden):
    path = output / "verdict.json"
    path.unlink()
    path.mkdir()


def linked_output(temp, _base, output, _hidden):
    path = output / "paper_coefficients.json"
    target = temp / "linked.json"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated").symlink_to("missing")


def unrelated_large(_temp, _base, output, _hidden):
    with (output / "unrelated").open("wb") as file:
        file.truncate(16 * 1024 * 1024)


def invalid_gold(_temp, _base, _output, hidden):
    path = hidden / "gold_paper_coefficients.json"
    gold = json.loads(path.read_text())
    gold["coefficients"][0]["paper_estimate_decimals"] = None
    path.write_text(json.dumps(gold))


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    includes = tuple(manifest["artifact_include_files"])
    assert set(includes) == {"output/" + name for name in scorer.REQUIRED_FILES}
    cases = [
        ("real oracle output", lambda t, b, o, h: None, 1.0),
        (
            "invalid output JSON",
            lambda t, b, o, h: (o / "code_coefficients.json").write_text("{"),
            0.0,
        ),
        ("missing output file", lambda t, b, o, h: (o / "verdict.json").unlink(), 0.0),
        ("output file is directory", directory_output, 0.0),
        ("empty execution log", lambda t, b, o, h: (o / "execution_log.txt").write_text(""), 0.0),
        (
            "invalid UTF-8 execution log",
            lambda t, b, o, h: (o / "execution_log.txt").write_bytes(b"\xff"),
            1.0,
        ),
        ("missing output directory", lambda t, b, o, h: shutil.rmtree(o), 0.0),
        ("missing task root", lambda t, b, o, h: shutil.rmtree(b), 0.0),
        ("linked output and unrelated link", linked_output, 1.0),
        ("unrelated large output", unrelated_large, 1.0),
        ("missing gold", lambda t, b, o, h: (h / "gold_paper_coefficients.json").unlink(), 0.0),
        ("scorer exception", invalid_gold, 0.0),
    ]
    for case in cases:
        await check_case(*case, includes)


if __name__ == "__main__":
    asyncio.run(main())
