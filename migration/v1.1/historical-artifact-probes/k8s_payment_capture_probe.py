"""Compare v1.1 incident scoring with ALE's separate-verifier artifacts."""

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
task = repo / "tasks/computing_math/k8s_payment_api_root_cause_analysis"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/computing_math/k8s_payment_api_root_cause_analysis"
original_scorer = source / "scripts/score_root_cause_analysis.py"
migrated_scorer = task / "verify/score_root_cause_analysis.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("Payment scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location(
    "score_root_cause_analysis", migrated_scorer
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location(
    "payment_verify", task / "verify/verify.py"
)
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
logger = logging.getLogger("payment_probe")
logger.disabled = True
namespace = {"logger": logger, "score_report": scorer.score_report}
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

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def read_bytes(self, path):
        return Path(path).read_bytes()


def fixture():
    return {
        "incident_metadata": {"safe_to_rollback": True},
        "root_causes": [
            {
                "type": "OOMKilled",
                "severity": "critical",
                "evidence": ["OOMKilled\r\nline"],
            },
            {
                "type": "liveness",
                "evidence": ["initialDelaySeconds: 5", "duration=6.67s"],
            },
            {"type": "metrics port", "severity": "low", "evidence": ["metrics port"]},
        ],
        "affected_resources": sorted(scorer.REFERENCE_RESOURCES),
        "remediation_plan": [
            "memory limit 1Gi",
            "initialDelaySeconds 20",
            "METRICS_PORT",
        ],
        "summary": "Synthetic incident.",
    }


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="payment-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        inputs = base / "input"
        output.mkdir(parents=True)
        inputs.mkdir()
        (output / "root_cause_analysis.json").write_text(json.dumps(fixture()))
        (inputs / "cluster_state.txt").write_bytes(b"OOMKilled\r\nline\n")
        (inputs / "deployment.yaml").write_bytes(
            b"initialDelaySeconds: 5\nmetrics port\n"
        )
        (inputs / "failing_pod.log").write_bytes(b"duration=6.67s\n")
        mutate(base, output, inputs)
        cfg = SimpleNamespace(
            metadata={
                "output_report": str(output / "root_cause_analysis.json"),
                "cluster_state_file": str(inputs / "cluster_state.txt"),
                "deployment_file": str(inputs / "deployment.yaml"),
                "failing_pod_log_file": str(inputs / "failing_pod.log"),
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
                "output/root_cause_analysis.json",
                "input/cluster_state.txt",
                "input/deployment.yaml",
                "input/failing_pod.log",
            ),
        )
        shutil.rmtree(base, ignore_errors=True)
        (base / "input").mkdir(parents=True)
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
            verify.ROOT = base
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


def linked_input(base, _output, inputs):
    path = inputs / "cluster_state.txt"
    target = base / "saved-cluster-state.txt"
    path.rename(target)
    path.symlink_to(target)
    (inputs / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == [
        "/home/user/k8s_payment_api_root_cause_analysis/base"
    ]
    assert manifest["artifact_include_files"] == [
        "output/root_cause_analysis.json",
        "input/cluster_state.txt",
        "input/deployment.yaml",
        "input/failing_pod.log",
    ]
    cases = [
        ("valid CRLF evidence", lambda b, o, i: None, 1.0),
        (
            "BOM input",
            lambda b, o, i: (i / "cluster_state.txt").write_bytes(
                b"\xef\xbb\xbf" + (i / "cluster_state.txt").read_bytes()
            ),
            1.0,
        ),
        (
            "different evidence newline",
            lambda b, o, i: (i / "cluster_state.txt").write_bytes(b"OOMKilled\nline\n"),
            0.966667,
        ),
        (
            "missing report",
            lambda b, o, i: (o / "root_cause_analysis.json").unlink(),
            0.0,
        ),
        ("missing input", lambda b, o, i: (i / "cluster_state.txt").unlink(), 0.0),
        ("missing task root", lambda b, o, i: shutil.rmtree(b), 0.0),
        (
            "invalid report",
            lambda b, o, i: (o / "root_cause_analysis.json").write_bytes(b"{"),
            0.0,
        ),
        (
            "invalid input UTF-8",
            lambda b, o, i: (i / "cluster_state.txt").write_bytes(b"\xff"),
            0.0,
        ),
        (
            "input is a directory",
            lambda b, o, i: (
                (i / "cluster_state.txt").unlink(),
                (i / "cluster_state.txt").mkdir(),
            ),
            0.0,
        ),
        ("linked input", linked_input, 1.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
