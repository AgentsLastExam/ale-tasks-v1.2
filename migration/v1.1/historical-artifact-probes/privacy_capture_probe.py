"""Compare v1.1 privacy scoring with ALE's separate-verifier artifacts."""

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
task = repo / "tasks/business_finance/llm_ecosystem_privacy_audit_realdata_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source_prefix = "tasks/business_finance/llm_ecosystem_privacy_audit_realdata_1"


def source_file(name):
    return subprocess.check_output(
        ["git", "-C", str(source_repo), "show", f"{expected}:{source_prefix}/{name}"]
    )


migrated_scorer = task / "verify/score_outputs.py"
if source_file("scripts/score_outputs.py") != migrated_scorer.read_bytes():
    raise ValueError("Privacy scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location(
    "privacy_verify", task / "verify/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse(source_file("main.py"))
names = {"_decode", "evaluate"}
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
logger = logging.getLogger("privacy_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "score_submission": scorer.score_submission,
    "zero_report": scorer.zero_report,
}
exec(compile(module, "frozen-v1.1-main.py", "exec"), namespace)  # noqa: S102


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

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def read_file(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="privacy-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "assets"
        reference.mkdir()
        policy = json.dumps(
            {
                "violations": [
                    {
                        "severity": "CRITICAL",
                        "action_domain": "example",
                        "api_name": "lookup",
                        "data_field_name": "identifier",
                        "data_type": "personal",
                        "policy_clause": "example policy",
                    }
                ]
            }
        )
        csv = "domain,amplification_factor\nexample,1\n"
        (output / "policy_violations.json").write_text(policy)
        (output / "cross_domain_exposure_report.csv").write_text(csv)
        (reference / "policy_violations_reference.json").write_text(policy)
        (reference / "cross_domain_exposure_reference.csv").write_text(csv)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "policy_output_file": str(output / "policy_violations.json"),
                "exposure_output_file": str(
                    output / "cross_domain_exposure_report.csv"
                ),
                "policy_reference_file": str(
                    reference / "policy_violations_reference.json"
                ),
                "exposure_reference_file": str(
                    reference / "cross_domain_exposure_reference.csv"
                ),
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
                "output/policy_violations.json",
                "output/cross_domain_exposure_report.csv",
            ),
        )

        # Exercise separate-verifier restoration, including missing-root cleanup.
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "output/policy_violations.json").write_text(policy)
        (base / "output/cross_domain_exposure_report.csv").write_text(csv)
        (base / "stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "stale.txt").exists()

        old_env = {
            name: os.environ.get(name)
            for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.REFERENCE = reference
            verify.main()
            migrated = json.loads((temp / "rewards.json").read_text())["rewards"][
                "overall"
            ]
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_score, (name, original, migrated)
        print(f"{name}: original and ALE scores match ({migrated})")


def linked_output(base, output, _reference):
    path = output / "policy_violations.json"
    target = base / "saved-policy.json"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


def different_newlines(_base, output, reference):
    (output / "cross_domain_exposure_report.csv").write_bytes(
        b'domain,amplification_factor\n"bank\rblue",1\n'
    )
    (reference / "cross_domain_exposure_reference.csv").write_bytes(
        b'domain,amplification_factor\n"bank\nblue",1\n'
    )


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == [
        "/home/user/llm_ecosystem_privacy_audit_realdata_1/base"
    ]
    assert manifest["artifact_include_files"] == [
        "output/policy_violations.json",
        "output/cross_domain_exposure_report.csv",
    ]
    cases = [
        ("valid", lambda b, o, r: None, 1.0),
        (
            "wrong domain",
            lambda b, o, r: (o / "cross_domain_exposure_report.csv").write_text(
                "domain,amplification_factor\nother,1\n"
            ),
            0.5,
        ),
        (
            "no policy findings",
            lambda b, o, r: (o / "policy_violations.json").write_text(
                '{"violations": []}'
            ),
            0.5,
        ),
        (
            "missing policy",
            lambda b, o, r: (o / "policy_violations.json").unlink(),
            0.0,
        ),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0),
        (
            "policy is a directory",
            lambda b, o, r: (
                (o / "policy_violations.json").unlink(),
                (o / "policy_violations.json").mkdir(),
            ),
            0.0,
        ),
        (
            "missing reference",
            lambda b, o, r: (r / "policy_violations_reference.json").unlink(),
            0.0,
        ),
        (
            "invalid policy",
            lambda b, o, r: (o / "policy_violations.json").write_text("{"),
            0.0,
        ),
        (
            "policy starts with BOM",
            lambda b, o, r: (o / "policy_violations.json").write_bytes(
                b"\xef\xbb\xbf" + (o / "policy_violations.json").read_bytes()
            ),
            0.0,
        ),
        (
            "reference policy starts with BOM",
            lambda b, o, r: (r / "policy_violations_reference.json").write_bytes(
                b"\xef\xbb\xbf" + (r / "policy_violations_reference.json").read_bytes()
            ),
            0.0,
        ),
        (
            "CSV starts with BOM",
            lambda b, o, r: (o / "cross_domain_exposure_report.csv").write_bytes(
                b"\xef\xbb\xbf" + (o / "cross_domain_exposure_report.csv").read_bytes()
            ),
            0.5,
        ),
        ("CSV retains embedded newline bytes", different_newlines, 0.5),
        (
            "invalid UTF-8",
            lambda b, o, r: (o / "cross_domain_exposure_report.csv").write_bytes(
                b"\xff"
            ),
            0.0,
        ),
        ("linked output", linked_output, 1.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
