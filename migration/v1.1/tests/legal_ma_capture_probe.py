"""Compare the v1.1 legal scorer and ALE's shared-verifier artifact path."""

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
task = repo / "tasks/business_finance/legal_ma_consistency_audit_01"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/business_finance/legal_ma_consistency_audit_01"
original_scorer = source / "scripts/score_audit_report.py"
migrated_scorer = task / "verify/score_audit_report.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("M&A scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_audit_report", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("legal_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
entry = next(
    node
    for node in tree.body
    if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
)
entry.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        entry,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("legal_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "Path": Path,
    "tempfile": tempfile,
    "json": json,
    "score_report_text": scorer.score_report_text,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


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

    async def read_bytes(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="legal-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        reference = temp / "gold_findings.json"
        report = output / "audit_report.md"
        report.write_text(
            "# Finding 1: announcement typo\n"
            "Announcement, Page 1: 空股股东 should read 控股股东\n"
        )
        reference.write_text(json.dumps({"required_findings": [{"id": "target_a"}]}))
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "synthetic-0",
                "output_file": str(report),
                "gold_findings_file": str(reference),
            }
        )
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        captured_root = await sink.collect(
            sandbox, str(base), "base", includes=("output/audit_report.md",)
        )
        captured_report = captured_root / "output/audit_report.md"
        if report.is_file():
            assert captured_report.read_bytes() == report.read_bytes()
        else:
            assert not captured_report.exists()
        assert not (captured_root / "output/unrelated-link").exists()
        # The shared verifier scores the solver's files; ALE retains this snapshot in the run.
        old_env = {
            name: os.environ.get(name)
            for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = report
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
    path = output / "audit_report.md"
    target = base / "saved-report.md"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/legal_ma_consistency_audit_01/base"]
    assert manifest["artifact_include_files"] == ["output/audit_report.md"]
    cases = [
        ("valid", lambda b, o, r: None, 1.0),
        (
            "wrong page",
            lambda b, o, r: (o / "audit_report.md").write_text(
                "# Finding 1: announcement typo\n"
                "Announcement, Page 99: 空股股东 should read 控股股东\n"
            ),
            0.9,
        ),
        (
            "unsupported finding",
            lambda b, o, r: (o / "audit_report.md").write_text(
                (o / "audit_report.md").read_text()
                + "\n## Finding 2: Unsupported discrepancy\nNo support.\n"
            ),
            0.8,
        ),
        ("missing report", lambda b, o, r: (o / "audit_report.md").unlink(), 0.0),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0),
        (
            "report is a directory",
            lambda b, o, r: (
                (o / "audit_report.md").unlink(),
                (o / "audit_report.md").mkdir(),
            ),
            0.0,
        ),
        ("missing reference", lambda b, o, r: r.unlink(), 0.0),
        ("invalid reference", lambda b, o, r: r.write_text("{"), 0.0),
        ("reference is a directory", lambda b, o, r: (r.unlink(), r.mkdir()), 0.0),
        ("linked output", linked_output, 1.0),
        (
            "oversized report",
            lambda b, o, r: (o / "audit_report.md").write_text("x" * 200_001),
            0.0,
        ),
        (
            "invalid output bytes",
            lambda b, o, r: (o / "audit_report.md").write_bytes(b"\xff"),
            0.0,
        ),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
