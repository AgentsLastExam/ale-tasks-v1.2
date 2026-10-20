"""Compare the frozen CRF evaluator and ALE verifier on local artifacts.

Requires the private v1.1 reference-derived oracle. This does not exercise
Docker artifact capture or prove that an agent can produce the mapping.
"""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
task_id = "health_medicine/crf_sdtm_mapping_1"
task = repo / "tasks" / task_id
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
asset_repo = Path(os.environ["ALE_V11_ASSET_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks" / task_id
for original, migrated in (
    ("score_crf_sdtm_mapping.py", "score_outputs.py"),
    ("cm_contract.py", "cm_contract.py"),
):
    if (source / "scripts" / original).read_bytes() != (
        task / "verify" / migrated
    ).read_bytes():
        raise ValueError("CRF scorer differs from the frozen release")

sys.path.insert(0, str(task / "verify"))
spec = importlib.util.spec_from_file_location(
    "score_outputs", task / "verify/score_outputs.py"
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("crf_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
names = {"_as_text", "evaluate"}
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
logger = logging.getLogger("crf_scoring_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "score_mapping_csv": scorer.score_mapping_csv,
    "_log_score": lambda *_: None,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102

manifest = json.loads((task / "image/asset-sources.json").read_text())
assets = {
    entry["destination"]: entry.get("output_sha256", entry["sha256"])
    for entry in manifest["assets"]
}
fixture = asset_repo / "tasks" / task_id / "oracle/assets/cm_mapping.csv"
reference_bytes = fixture.read_bytes()
if (
    hashlib.sha256(reference_bytes).hexdigest()
    != assets["oracle/assets/cm_mapping.csv"]
):
    raise ValueError("CRF oracle does not match the pinned reference")
if assets["oracle/assets/cm_mapping.csv"] != assets["verify/assets/cm_mapping.csv"]:
    raise ValueError("CRF oracle and verifier references differ")


class Session:
    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes()


def fail_scorer(*_args, **_kwargs):
    raise RuntimeError("simulated scorer failure")


async def run_case(name, mutate, expected_result, *, fail=False):
    with tempfile.TemporaryDirectory(
        prefix="crf-score-probe-", dir="/dev/shm"
    ) as directory:
        temp = Path(directory)
        output = temp / "cm_mapping.csv"
        reference = temp / "assets/cm_mapping.csv"
        reference.parent.mkdir()
        output.write_bytes(reference_bytes)
        reference.write_bytes(reference_bytes)
        mutate(output, reference)
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "output_file": str(output),
                "reference_file": str(reference),
            }
        )
        original_scorer, migrated_scorer = (
            namespace["score_mapping_csv"],
            verify.score_mapping_csv,
        )
        if fail:
            namespace["score_mapping_csv"] = fail_scorer
            verify.score_mapping_csv = fail_scorer
        try:
            try:
                original = ("score", (await namespace["evaluate"](cfg, Session()))[0])
            except RuntimeError as error:
                original = ("error", type(error).__name__)
            old_env = {
                key: os.environ.get(key)
                for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
            }
            old_cwd = Path.cwd()
            try:
                os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
                os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
                os.chdir(temp)
                verify.OUTPUT = output
                try:
                    verify.main()
                    migrated = (
                        "score",
                        json.loads((temp / "rewards.json").read_text())["rewards"][
                            "overall"
                        ],
                    )
                except RuntimeError as error:
                    migrated = ("error", type(error).__name__)
            finally:
                os.chdir(old_cwd)
                for key, value in old_env.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value
        finally:
            namespace["score_mapping_csv"] = original_scorer
            verify.score_mapping_csv = migrated_scorer
        assert original == migrated == expected_result, (name, original, migrated)
        print(f"{name}: {migrated}")


def make_directory(path):
    path.unlink()
    path.mkdir()


async def main():
    cases = [
        ("reference output", lambda o, r: None, ("score", 1.0), False),
        ("missing output", lambda o, r: o.unlink(), ("score", 0.0), False),
        ("missing reference", lambda o, r: r.unlink(), ("score", 0.0), False),
        ("output is directory", lambda o, r: make_directory(o), ("score", 0.0), False),
        (
            "reference is directory",
            lambda o, r: make_directory(r),
            ("score", 0.0),
            False,
        ),
        (
            "UTF-8 BOM",
            lambda o, r: o.write_bytes(b"\xef\xbb\xbf" + o.read_bytes()),
            ("score", 1.0),
            False,
        ),
        ("invalid UTF-8", lambda o, r: o.write_bytes(b"\xff"), ("score", 0.0), False),
        (
            "invalid CSV",
            lambda o, r: o.write_text('"unterminated'),
            ("score", 0.0),
            False,
        ),
        ("scorer failure", lambda o, r: None, ("error", "RuntimeError"), True),
    ]
    for name, mutate, expected_result, fail in cases:
        await run_case(name, mutate, expected_result, fail=fail)


asyncio.run(main())
