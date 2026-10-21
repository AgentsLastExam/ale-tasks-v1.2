"""Compare v1.1 SEC scoring before and after ALE's selected artifact snapshot."""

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
task = repo / "tasks/business_finance/sec_10k_financial_parsing"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/business_finance/sec_10k_financial_parsing"
scorer_path = task / "verify/score_outputs.py"
assert scorer_path.read_bytes() == (source / "scripts/score_outputs.py").read_bytes()
spec = importlib.util.spec_from_file_location("score_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("sec_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
selected = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    and node.name in {"_extract_json_payload", "evaluate"}
]
assert len(selected) == 2
for node in selected:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *selected,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("sec_capture_probe")
logger.disabled = True
namespace = {
    "json": json,
    "logger": logger,
    "_read_script": lambda name: (source / "scripts" / name).read_text(),
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.interface = self
        self.stages = {}

    async def exec(self, argv, **kwargs):
        # Map the sandbox's staging directory onto tmpfs for the local probe.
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

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, contents):
        Path(path).write_text(contents)

    async def run_command(self, command, check=False):
        process = await asyncio.create_subprocess_exec(
            "/bin/bash",
            "-lc",
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=60)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score, includes, directories):
    with tempfile.TemporaryDirectory(prefix="sec-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, reference = temp / "base", temp / "reference"
        output = base / "output"
        for root in (
            output / "extractions",
            output / "raw_extractions",
            output / "run2_extractions",
            reference / "ground_truth",
            reference / "raw_text_baselines",
        ):
            root.mkdir(parents=True)
        financials = {field: 1 for field in scorer.FINANCIAL_FIELDS}
        financials["total_assets"] = 2
        prediction = {field: "a" for field in scorer.METADATA_FIELDS}
        prediction["financials"] = financials
        qa = {
            "Q1": {"ticker": "A", "pct_increase": 1.0},
            "Q2": {"ticker": "B", "fiscal_year": 2020, "operating_margin_pct": 2.0},
            "Q3": {"ranking": ["A", "B"]},
        }
        for root in (
            output / "extractions",
            output / "run2_extractions",
            reference / "ground_truth",
        ):
            (root / "filing.json").write_text(json.dumps(prediction))
        for root in (output / "raw_extractions", reference / "raw_text_baselines"):
            (root / "filing.txt").write_text("same source text")
        (output / "qa_answers.json").write_text(json.dumps(qa))
        (reference / "qa_ground_truth.json").write_text(json.dumps(qa))
        (reference / "validation_manifest.json").write_text(
            json.dumps({"validation_filing_stems": ["filing"]})
        )
        (reference / "cross_validation_expectations.json").write_text(
            json.dumps({"filing": {"check_passed": True}})
        )
        mutate(temp, base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "eval_tmp_dir": str(temp / "original-verifier"),
                "reference_dir": str(reference),
                "reference_ground_truth_dir": str(reference / "ground_truth"),
                "reference_baselines_dir": str(reference / "raw_text_baselines"),
                "reference_qa_file": str(reference / "qa_ground_truth.json"),
                "validation_manifest_file": str(reference / "validation_manifest.json"),
                "cross_validation_expectations_file": str(
                    reference / "cross_validation_expectations.json"
                ),
                "extraction_output_dir": str(output / "extractions"),
                "raw_extractions_output_dir": str(output / "raw_extractions"),
                "qa_output_file": str(output / "qa_answers.json"),
                "run2_output_dir": str(output / "run2_extractions"),
            }
        )
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=includes, include_directories=directories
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
            verify.main()
            migrated = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_score, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})", flush=True)


def directory_qa(_temp, _base, output, _reference):
    path = output / "qa_answers.json"
    path.unlink()
    path.mkdir()


def directory_raw(_temp, _base, output, _reference):
    path = output / "raw_extractions/filing.txt"
    path.unlink()
    path.mkdir()


def linked_output(temp, _base, output, _reference):
    source = output / "raw_extractions"
    target = temp / "linked-raw"
    source.rename(target)
    source.symlink_to(target, target_is_directory=True)
    (output / "unrelated").symlink_to("missing")


def linked_filing(temp, _base, output, _reference):
    path = output / "extractions/filing.json"
    target = temp / "linked-filing.json"
    path.rename(target)
    path.symlink_to(target)


def unrelated_output(_temp, _base, output, _reference):
    with (output / "unrelated").open("wb") as stream:
        stream.truncate(16 * 1024 * 1024)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/sec_10k_financial_parsing/base"]
    includes = tuple(manifest["artifact_include_files"])
    directories = tuple(manifest["artifact_include_directories"])
    cases = [
        ("perfect submission", lambda t, b, o, r: None, 1.0),
        ("missing QA", lambda t, b, o, r: (o / "qa_answers.json").unlink(), 0.75),
        ("QA is directory", directory_qa, 0.75),
        ("raw file is directory", directory_raw, 0.0),
        ("missing second pass", lambda t, b, o, r: shutil.rmtree(o / "run2_extractions"), 0.9),
        ("missing raw text", lambda t, b, o, r: (o / "raw_extractions/filing.txt").unlink(), 0.4),
        (
            "invalid prediction",
            lambda t, b, o, r: (o / "extractions/filing.json").write_text("{"),
            0.4,
        ),
        ("missing output root", lambda t, b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda t, b, o, r: shutil.rmtree(b), 0.0),
        ("missing reference", lambda t, b, o, r: (r / "qa_ground_truth.json").unlink(), 0.0),
        ("linked raw directory and unrelated link", linked_output, 1.0),
        ("linked filing inside selected directory", linked_filing, 1.0),
        ("unrelated large output", unrelated_output, 1.0),
    ]
    for case in cases:
        await check_case(*case, includes, directories)


asyncio.run(main())
