"""Compare the v1.1 factor scorer with ALE's shared verifier."""

import ast
import asyncio
import importlib.util
import json
import logging
import math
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
task = repo / "tasks/business_finance/ff5_public_reconstruction"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/business_finance/ff5_public_reconstruction"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("FF5 scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("ff5_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {"_as_text", "_split_trace_paths", "_log_score", "evaluate"}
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
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        )
    ]
    + functions,
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("ff5_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "os": os,
    "json": json,
    "score_factor_csv": scorer.score_factor_csv,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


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

    async def read_file(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="ff5-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "assets"
        reference.mkdir()
        candidate = output / "ff5_factors_monthly_2015_onward.csv"
        gold = reference / "normalized_gold_2015_onward.csv"
        contract = reference / "evaluation_contract.json"
        trace = temp / "trace.txt"
        csv = "date,MKT_RF,SMB,HML,RMW,CMA\n" + "".join(
            f"2015-{month:02d},{month},{month + 1},{month + 2},{month + 3},{month + 4}\n"
            for month in range(1, 13)
        )
        candidate.write_text(csv)
        gold.write_text(csv)
        contract.write_text("{}")
        trace.write_text("https://github.com/example\n")
        mutate(base, candidate, gold, contract, trace)
        cfg = SimpleNamespace(
            metadata={
                "output_file": str(candidate),
                "reference_file": str(gold),
                "evaluation_contract_file": str(contract),
                "observable_trace_env": "FF5_PROBE_TRACE_PATHS",
            }
        )
        sandbox = Sandbox()
        old_env = {
            name: os.environ.get(name)
            for name in (
                "ALE_VERIFICATION_PATH",
                "ALE_VERDICT_PATH",
                "FF5_PROBE_TRACE_PATHS",
                "FF5_OBSERVABLE_TRACE_PATHS",
            )
        }
        try:
            os.environ["FF5_PROBE_TRACE_PATHS"] = str(trace)
            os.environ["FF5_OBSERVABLE_TRACE_PATHS"] = str(trace)
            try:
                original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
            except Exception as exc:  # noqa: BLE001
                original = ("error", type(exc).__name__)
            sink = _Artifacts(temp / "run")
            captured_root = await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=("output/ff5_factors_monthly_2015_onward.csv",),
            )
            captured = captured_root / "output/ff5_factors_monthly_2015_onward.csv"
            if candidate.is_file():
                assert captured.read_bytes() == candidate.read_bytes()
            else:
                assert not captured.exists()
            assert not (captured_root / "output/unrelated-link").exists()
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.ROOT = base
            verify.REFERENCE = reference
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"][
                        "overall"
                    ],
                )
            except Exception as exc:  # noqa: BLE001
                migrated = ("error", type(exc).__name__)
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original[0] == migrated[0] == expected[0], (name, original, migrated)
        if expected[0] == "score":
            assert math.isclose(original[1], expected[1]) and math.isclose(
                migrated[1], expected[1]
            ), (name, original, migrated)
        else:
            assert original[1] == migrated[1] == expected[1], (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})")


def linked_output(base, candidate, _gold, _contract, _trace):
    target = base / "saved-factors.csv"
    candidate.rename(target)
    candidate.symlink_to(target)
    (candidate.parent / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/ff5_public_reconstruction/base"]
    assert manifest["artifact_include_files"] == [
        "output/ff5_factors_monthly_2015_onward.csv"
    ]
    cases = [
        ("valid", lambda b, c, g, k, t: None, ("score", 1.0)),
        (
            "contract starts with BOM",
            lambda b, c, g, k, t: k.write_bytes(b"\xef\xbb\xbf{}"),
            ("score", 1.0),
        ),
        (
            "candidate starts with BOM",
            lambda b, c, g, k, t: c.write_bytes(b"\xef\xbb\xbf" + c.read_bytes()),
            ("score", 1.0),
        ),
        ("missing output", lambda b, c, g, k, t: c.unlink(), ("score", 0.0)),
        ("missing task root", lambda b, c, g, k, t: shutil.rmtree(b), ("score", 0.0)),
        ("missing reference", lambda b, c, g, k, t: g.unlink(), ("score", 0.0)),
        (
            "invalid output bytes",
            lambda b, c, g, k, t: c.write_bytes(b"\xff"),
            ("score", 0.0),
        ),
        (
            "invalid contract",
            lambda b, c, g, k, t: k.write_bytes(b"{"),
            ("error", "JSONDecodeError"),
        ),
        (
            "invalid contract bytes",
            lambda b, c, g, k, t: k.write_bytes(b"\xff"),
            ("error", "UnicodeDecodeError"),
        ),
        (
            "disallowed trace",
            lambda b, c, g, k, t: t.write_bytes(
                b"\xef\xbb\xbfhttps://disallowed.example/path"
            ),
            ("score", 0.0),
        ),
        (
            "unreadable trace text",
            lambda b, c, g, k, t: t.write_bytes(b"\xff"),
            ("score", 1.0),
        ),
        ("linked output", linked_output, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
