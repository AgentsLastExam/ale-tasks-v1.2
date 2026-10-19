"""Compare audience segmentation v1.1 scoring and ALE evidence capture.

The Task uses shared verification, so live verifier scores are compared
separately from simulated restoration of the run's captured evidence.
The optional unreadable-file observation runs as the local non-root user; it
does not reproduce the real Docker framework's privileged capture identity.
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
task = repo / "tasks/business_finance/digital_marketing_audience_segmentation_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/business_finance/digital_marketing_audience_segmentation_1"
scorer_path = source / "scripts/evaluate_segmentation.py"
assert scorer_path.read_bytes() == (task / "verify/evaluate_segmentation.py").read_bytes()
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    if entry["destination"].startswith(("oracle/assets/", "verify/assets/")):
        assert hashlib.sha256((task / entry["destination"]).read_bytes()).hexdigest() == entry.get(
            "output_sha256", entry["sha256"]
        )

spec = importlib.util.spec_from_file_location("evaluate_segmentation", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("audience_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
nodes = [
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
]
assert len(nodes) == 1
nodes[0].decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("audience_capture_probe")
logger.disabled = True
original = {"logger": logger, "score_segmentation": scorer.score_segmentation}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def exec(self, argv, **_kwargs):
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
            actual_path = json.loads(stdout)
            guest_path = "/tmp/" + Path(actual_path).name
            self.stages[guest_path] = actual_path
            stdout = json.dumps(guest_path).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(self.stages.get(source_path, source_path), target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score, capture_error=False):
    with tempfile.TemporaryDirectory(prefix="audience-capture-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output, reference = temp / "base", temp / "base/output", temp / "reference"
        shutil.copytree(task / "oracle/assets", output)
        shutil.copytree(task / "verify/assets", reference)
        mutate(temp, base, output, reference)
        metadata = {
            "segment_def_output": str(output / "segment_definition.json"),
            "roster_output": str(output / "audience_roster.csv"),
            "overlap_output": str(output / "overlap_report.tsv"),
            "segment_def_ref": str(reference / "segment_definition.json"),
            "roster_ref": str(reference / "audience_roster.csv"),
            "overlap_ref": str(reference / "overlap_report.tsv"),
        }
        sandbox = Sandbox()
        source_score = (await original["evaluate"](SimpleNamespace(metadata=metadata), sandbox))[0]
        verify.OUTPUT, verify.REFERENCE = output, reference
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")

        def live_score():
            verify.main()
            return json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]

        migrated_live = live_score()
        assert source_score == migrated_live == expected_score
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        try:
            await sink.collect(
                sandbox, str(base), "base", includes=tuple(manifest["artifact_include_files"])
            )
        except Exception as exc:
            print(
                f"{name}: original/live={source_score}, capture error={type(exc).__name__}",
                flush=True,
            )
            return capture_error and type(exc).__name__ == "ArtifactTransferError"
        if capture_error:
            raise AssertionError(f"{name}: expected capture to fail")
        shutil.rmtree(base, ignore_errors=True)
        await sink.restore(sandbox)
        restored = live_score()
        print(
            f"{name}: original/live/restored={source_score}/{migrated_live}/{restored}", flush=True
        )
        return restored == expected_score


def as_directory(output, name):
    path = output / name
    path.unlink()
    path.mkdir()


def linked_segment(temp, _base, output, _reference):
    target = temp / "linked-segment.json"
    (output / "segment_definition.json").rename(target)
    (output / "segment_definition.json").symlink_to(target)


def expose_pii(_temp, _base, output, _reference):
    path = output / "audience_roster.csv"
    text = path.read_text()
    path.write_text(text.replace("\n", ",age\n", 1))


def partial_roster(_temp, _base, output, _reference):
    path = output / "audience_roster.csv"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:226]))


async def main():
    cases = [
        ("oracle", lambda *_: None, 1.0, False),
        ("missing task root", lambda _t, b, _o, _r: shutil.rmtree(b), 0.0, False),
        ("missing roster", lambda _t, _b, o, _r: (o / "audience_roster.csv").unlink(), 0.0, False),
        (
            "invalid JSON",
            lambda _t, _b, o, _r: (o / "segment_definition.json").write_text("bad"),
            0.0,
            False,
        ),
        (
            "invalid UTF-8",
            lambda _t, _b, o, _r: (o / "overlap_report.tsv").write_bytes(b"\xff"),
            0.0,
            False,
        ),
        ("PII in roster", expose_pii, 0.0, False),
        ("partial roster", partial_roster, 0.8254, False),
        (
            "directory output",
            lambda _t, _b, o, _r: as_directory(o, "audience_roster.csv"),
            0.0,
            False,
        ),
        (
            "missing reference",
            lambda _t, _b, _o, r: (r / "overlap_report.tsv").unlink(),
            0.0,
            False,
        ),
        ("linked segment", linked_segment, 1.0, False),
    ]
    if os.geteuid() != 0:
        cases.append(
            (
                "unreadable output (local non-root simulation)",
                lambda _t, _b, o, _r: (o / "audience_roster.csv").chmod(0),
                0.0,
                True,
            )
        )
    results = [await check_case(*case) for case in cases]
    if not all(results):
        raise AssertionError(f"{results.count(False)} audience comparisons differed")


if __name__ == "__main__":
    asyncio.run(main())
