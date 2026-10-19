"""Compare v1.1 cell-translocation scoring with ALE artifact capture."""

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
task = repo / "tasks/life_sciences/cell_translocation_analysis"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/life_sciences/cell_translocation_analysis"
scorer_path = task / "verify/score_outputs.py"
assert scorer_path.read_bytes() == (source / "scripts/score_outputs.py").read_bytes()
spec = importlib.util.spec_from_file_location("score_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("cell_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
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
logger = logging.getLogger("cell_translocation_capture_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "TASK_NAME": "cell_translocation_analysis",
    "_as_text": lambda value: value.decode("utf-8") if isinstance(value, bytes) else str(value),
    "_log_score": lambda result: None,
    "score_output_bundle": scorer.score_output_bundle,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def exec(self, argv, **kwargs):
        # Map the Docker sandbox's temporary stage to tmpfs for this local probe.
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

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_outcome, includes):
    with tempfile.TemporaryDirectory(prefix="cell-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "reference"
        reference.mkdir()
        answer = json.dumps({"minimum_dose": 100, "positive_percentage": 0.5})
        csv = "ImageNumber,ObjectNumber,Location_x,Correlation_x,Intensity_x,Math_x\n"
        csv += "".join(f"{i},{i},1,1,1,1\n" for i in range(1, 21))
        for root in (output, reference):
            (root / "answer.json").write_text(answer)
            for name_csv in scorer.CSV_NAMES:
                (root / name_csv).write_text(csv)
        mutate(temp, base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "answer_output": str(output / "answer.json"),
                "output_csvs": {name: str(output / name) for name in scorer.CSV_NAMES},
                "answer_reference": str(reference / "answer.json"),
                "reference_csvs": {name: str(reference / name) for name in scorer.CSV_NAMES},
            }
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            original = ("error", type(exc).__name__)

        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=includes, preserve_file_directories=True
        )
        shutil.rmtree(base, ignore_errors=True)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists()
        assert not (output / "unrelated").exists()
        old_env = {
            key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT, verify.REFERENCE = output, reference
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:
                migrated = ("error", type(exc).__name__)
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_outcome, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})", flush=True)


def partial(_temp, _base, output, _reference):
    path = output / "Cytoplasm.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join(",".join(line.split(",")[:-1]) for line in lines) + "\n")


def output_directory(_temp, _base, output, _reference):
    path = output / "Cells.csv"
    path.unlink()
    path.mkdir()
    (path / "unselected").write_text("not needed")


def reference_directory(_temp, _base, _output, reference):
    path = reference / "Cells.csv"
    path.unlink()
    path.mkdir()


def linked_output(temp, _base, output, _reference):
    answer = output / "answer.json"
    target = temp / "linked-answer.json"
    answer.rename(target)
    answer.symlink_to(target)
    (output / "unrelated").symlink_to("missing")


def unrelated_output(_temp, _base, output, _reference):
    with (output / "unrelated").open("wb") as stream:
        stream.truncate(16 * 1024 * 1024)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/cell_translocation_analysis/base"]
    assert manifest["artifact_preserve_file_directories"] is True
    includes = tuple(manifest["artifact_include_files"])
    cases = [
        ("perfect outputs", lambda t, b, o, r: None, ("score", 1.0)),
        ("partial table", partial, ("score", 0.988333)),
        ("missing output", lambda t, b, o, r: (o / "Cells.csv").unlink(), ("score", 0.0)),
        ("missing output directory", lambda t, b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda t, b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing reference",
            lambda t, b, o, r: (r / "Cells.csv").unlink(),
            ("error", "RuntimeError"),
        ),
        (
            "missing output and reference",
            lambda t, b, o, r: ((o / "Cells.csv").unlink(), (r / "Cells.csv").unlink()),
            ("score", 0.0),
        ),
        ("output is directory", output_directory, ("error", "IsADirectoryError")),
        ("reference is directory", reference_directory, ("error", "IsADirectoryError")),
        (
            "invalid UTF-8 output",
            lambda t, b, o, r: (o / "answer.json").write_bytes(b"\xff"),
            ("error", "UnicodeDecodeError"),
        ),
        (
            "invalid answer JSON",
            lambda t, b, o, r: (o / "answer.json").write_text("{"),
            ("score", 0.0),
        ),
        (
            "invalid reference JSON",
            lambda t, b, o, r: (r / "answer.json").write_text("{"),
            ("score", 0.0),
        ),
        ("linked answer and unrelated link", linked_output, ("score", 1.0)),
        ("unrelated large output", unrelated_output, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case, includes)


asyncio.run(main())
