"""Compare v1.1 NSCLC scores with ALE's selected-file capture and verifier.

All inputs are supplied locally. No model, medical imaging data, VM, or Docker
is required. The oracle and truth are protected evaluator assets; do not copy
them into the repository or print their contents.
"""

import ast
import asyncio
import csv
import hashlib
import importlib.util
import json
import logging
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

REPO = Path(__file__).resolve().parents[3]
TASK = REPO / "tasks/health_medicine/nsclc_radiomics_cox_signature_v1"
SOURCE_REPO = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
ASSETS = Path(os.environ["ALE_NSCLC_ASSET_TASK"]).resolve(strict=True)
SOURCE = SOURCE_REPO / "tasks/health_medicine/nsclc_radiomics_cox_signature_v1"
HISTORICAL = Path(os.environ["ALE_NSCLC_HISTORICAL_CSV"]).resolve(strict=True)
DOCKER = Path(os.environ["ALE_NSCLC_DOCKER_CSV"]).resolve(strict=True)
REFERENCE = ASSETS / "verify/assets/reference/ground_truth.csv"
ORACLE = ASSETS / "oracle/assets/risk_scores.csv"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


expected_commit = json.loads((REPO / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual_commit = subprocess.check_output(
    ["git", "-C", str(SOURCE_REPO), "rev-parse", "HEAD"], text=True
).strip()
assert actual_commit == expected_commit
frozen_scorer = SOURCE / "scripts/verify_outputs.py"
assert frozen_scorer.read_bytes() == (TASK / "verify/verify_outputs.py").read_bytes()
assets_manifest = json.loads((TASK / "image/asset-sources.json").read_text())
assert digest(REFERENCE) == assets_manifest["ground_truth_sha256"]
assert digest(ORACLE) == assets_manifest["oracle_sha256"]
assert digest(HISTORICAL) == "a95b415220d2d00466a461a261db130dbed037a07f78d284910880d283f37fec"
assert digest(DOCKER) == "6e35613df986a20e7d8b0000d72abc37a4f0f352e07f462087258288c653e008"

spec = importlib.util.spec_from_file_location("verify_outputs", frozen_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("nsclc_verify", TASK / "verify/verify.py")
wrapper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wrapper)

tree = ast.parse((SOURCE / "main.py").read_text())
entry = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate")
entry.decorator_list = []
module = ast.Module(
    body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), entry],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("nsclc_capture_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "_read_script": lambda name: frozen_scorer.read_text(),
}
exec(compile(module, str(SOURCE / "main.py"), "exec"), namespace)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def run_command(self, command):
        # Commands come from the frozen evaluator, with controlled tmpfs paths.
        if command.startswith('python "'):
            command = shlex.quote(sys.executable) + command[len('python'):]
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=30)
        return {"output": stdout.decode(), "exit_code": process.returncode}

    async def write_file(self, path, content):
        Path(path).write_text(content)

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
        return SimpleNamespace(ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode())

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


def constant_risk(candidate):
    with candidate.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, list(reader)
    for row in rows:
        row["risk_score"] = "0"
    with candidate.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def oversized_unknown_patient(candidate):
    with candidate.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, list(reader)
    rows[0]["PatientID"] = "x" * 70000
    with candidate.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


async def check_case(name, fixture, mutation, expected):
    with tempfile.TemporaryDirectory(prefix="nsclc-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        reference_dir = temp / "reference"
        output.mkdir(parents=True)
        reference_dir.mkdir()
        candidate = output / "risk_scores.csv"
        shutil.copyfile(fixture, candidate)
        shutil.copyfile(REFERENCE, reference_dir / "ground_truth.csv")
        mutation(candidate)
        cfg = SimpleNamespace(metadata={
            "risk_scores_file": str(candidate),
            "remote_output_dir": str(output),
            "reference_dir": str(reference_dir),
        })
        namespace["EVAL_TMP_DIR"] = str(temp / "frozen-eval")
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=("output/risk_scores.csv",))
        shutil.rmtree(base)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists()

        old_cwd = Path.cwd()
        old_env = {key: os.environ.get(key) for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")}
        try:
            os.chdir(temp)
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            (temp / "assets").mkdir()
            shutil.copytree(reference_dir, temp / "assets/reference")
            wrapper.ROOT = base
            wrapper.main()
            migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        finally:
            os.chdir(old_cwd)
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected, (name, original, migrated, expected)
        print(f"{name}: original and ALE {expected}", flush=True)


async def main():
    manifest = yaml.safe_load((TASK / "task.yaml").read_text())
    assert manifest["artifact_include_files"] == ["output/risk_scores.csv"]
    cases = [
        ("reference oracle", ORACLE, lambda p: None, 1.0),
        ("replayed VM agent", HISTORICAL, lambda p: None, 0.0),
        ("fresh Docker agent", DOCKER, lambda p: None, 0.55006),
        ("constant risks", ORACLE, constant_risk, 0.0),
        ("unknown long patient ID", ORACLE, oversized_unknown_patient, 0.0),
        ("missing output", ORACLE, lambda p: p.unlink(), 0.0),
        ("malformed CSV", ORACLE, lambda p: p.write_text("invalid\n"), 0.0),
    ]
    for case in cases:
        await check_case(*case)


if __name__ == "__main__":
    asyncio.run(main())
