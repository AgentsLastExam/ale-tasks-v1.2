"""Compare Basel v1.1 scoring and ALE's shared-verifier artifact path."""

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
task = repo / "tasks/business_finance/basel_operational_risk_bia_cn"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/business_finance/basel_operational_risk_bia_cn"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Basel scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("basel_verify", task / "verify/verify.py")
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
logger = logging.getLogger("basel_probe")
logger.disabled = True
namespace = {"SCORE_SCRIPT": original_scorer.read_text(), "logger": logger, "json": json}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.interface = self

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

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, content):
        Path(path).write_text(content)

    async def run_command(self, command):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="basel-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "assets"
        reference.mkdir()
        events = "Event_ID,Loss_Event_Category,Business_Line,Loss_Amount_CNY\n" + "".join(
            f"event{i},EL1,BL1,{1000 + i}\n" for i in range(60)
        )
        capital = json.dumps(
            {
                "alpha_coefficient": 0.15,
                "gross_income_years": {"2024": 100000},
                "positive_gi_sum_cny": 100000,
                "number_of_years": 1,
                "average_annual_gi_cny": 100000,
                "or_regulatory_capital_cny": 15000,
            }
        )
        (output / "classified_events.csv").write_text(events)
        (output / "capital_calculation.json").write_text(capital)
        (output / "execution_log.txt").write_text("Completed analysis\n")
        (reference / "gold_classified_events.csv").write_text(events)
        (reference / "gold_capital_calculation.json").write_text(capital)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "reference_dir": str(reference),
                "eval_tmp_dir": str(temp / "original-evaluator"),
                "remote_output_dir": str(output),
            }
        )
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=(
                "output/classified_events.csv",
                "output/capital_calculation.json",
                "output/execution_log.txt",
            ),
        )
        # This task uses ALE's shared verifier: it reads the solver's paths,
        # while the selected artifact snapshot is retained for the run record.
        old_env = {
            name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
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


def linked_output(base, output, _reference):
    path = output / "classified_events.csv"
    target = base / "saved-events.csv"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/basel_operational_risk_bia_cn/base"]
    assert manifest["artifact_include_files"] == [
        "output/classified_events.csv",
        "output/capital_calculation.json",
        "output/execution_log.txt",
    ]
    cases = [
        ("valid", lambda b, o, r: None, 1.0),
        ("missing output file", lambda b, o, r: (o / "capital_calculation.json").unlink(), 0.0),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0),
        ("empty log", lambda b, o, r: (o / "execution_log.txt").write_text(""), 0.0),
        ("invalid capital", lambda b, o, r: (o / "capital_calculation.json").write_text("{"), 0.0),
        ("missing reference", lambda b, o, r: (r / "gold_classified_events.csv").unlink(), 0.0),
        ("missing reference directory", lambda b, o, r: shutil.rmtree(r), 0.0),
        (
            "reference is directory",
            lambda b, o, r: (
                (r / "gold_classified_events.csv").unlink(),
                (r / "gold_classified_events.csv").mkdir(),
            ),
            0.0,
        ),
        ("linked output", linked_output, 1.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
