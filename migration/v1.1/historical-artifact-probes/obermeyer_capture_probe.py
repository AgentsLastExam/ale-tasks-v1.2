"""Compare v1.1 Obermeyer scoring and ALE selected-artifact capture.

Set ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO and stage the pinned Task
assets before running. Scratch data stays in memory.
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

repo = Path(__file__).resolve().parents[3]
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
engine = Path(os.environ["ALE_V11_ENGINE_REPO"]).resolve(strict=True)
for package in ("ale-core", "ale-run", "ale-verify"):
    sys.path.insert(0, str(engine / "packages" / package / "src"))
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

task = repo / "tasks/health_medicine/obermeyer_bias_reproduction"
source = source_repo / "tasks/health_medicine/obermeyer_bias_reproduction"
assert (
    subprocess.check_output(
        ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
    ).strip()
    == json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
)
assert (source / "scripts/score_outputs.py").read_bytes() == (
    task / "verify/score_outputs.py"
).read_bytes()
fixture_paths = {
    "image/assets/input/analysis_data.csv",
    "verify/assets/reference_metrics.json",
    "oracle/assets/full_predictions.csv",
    "oracle/assets/baseline_analysis_report.md",
    "oracle/assets/revised_analysis_report.md",
}
checked = set()
for entry in json.loads((task / "image/asset-sources.json").read_text())["assets"]:
    if entry["destination"] in fixture_paths:
        checked.add(entry["destination"])
        assert hashlib.sha256(
            (task / entry["destination"]).read_bytes()
        ).hexdigest() == entry.get("output_sha256", entry["sha256"])
assert checked == fixture_paths
spec = importlib.util.spec_from_file_location(
    "score_outputs", source / "scripts/score_outputs.py"
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location(
    "obermeyer_verify", task / "verify/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
names = {"_as_text", "evaluate"}
nodes = [
    n
    for n in tree.body
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names
]
assert {n.name for n in nodes} == names
for n in nodes:
    n.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("probe")
logger.disabled = True
orig = {
    "logger": logger,
    "TASK_NAME": "obermeyer_bias_reproduction",
    "score_output_bundle": scorer.score_output_bundle,
    "_log_score": lambda *args: None,
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), orig)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def exec(self, argv, **kwargs):
        staging = len(argv) > 2 and argv[1] == "-c" and "ale-artifact-" in argv[2]
        if staging:
            argv = [*argv]
            argv[2] = argv[2].replace("dir='/tmp'", "dir='/dev/shm'")
        elif argv[0] == "rm" and argv[-1] in self.stages:
            argv = [*argv[:-1], self.stages.pop(argv[-1])]
        p = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, err = await asyncio.wait_for(p.communicate(), 30)
        if staging and p.returncode == 0:
            data = json.loads(out)
            actual = data["stage"]
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            data["stage"] = guest
            out = json.dumps(data).encode()
        return SimpleNamespace(
            ok=p.returncode == 0, stdout=out.decode(), stderr=err.decode()
        )

    async def download_dir(self, src, dst):
        shutil.copytree(self.stages.get(src, src), dst, dirs_exist_ok=True)

    async def upload_dir(self, src, dst):
        shutil.copytree(src, dst, dirs_exist_ok=True)


def as_dir(path):
    path.unlink()
    path.mkdir()


def outcome_error(exc):
    return (
        "error",
        type(exc).__name__,
        Path(exc.filename).name if getattr(exc, "filename", None) else "",
    )


async def check(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="obermeyer-parity-", dir="/dev/shm") as d:
        temp = Path(d)
        base = temp / "base"
        inp = base / "input"
        inp.mkdir(parents=True)
        output = base / "output"
        shutil.copytree(task / "oracle/assets", output)
        shutil.copyfile(
            task / "image/assets/input/analysis_data.csv", inp / "analysis_data.csv"
        )
        stage = temp / "verifier"
        assets = stage / "assets"
        assets.mkdir(parents=True)
        ref = assets / "reference_metrics.json"
        shutil.copyfile(task / "verify/assets/reference_metrics.json", ref)
        mutate(temp, base, output, ref)
        meta = {
            "predictions_output": str(output / "full_predictions.csv"),
            "analysis_data_file": str(inp / "analysis_data.csv"),
            "reference_metrics_file": str(ref),
            "baseline_report_output": str(output / "baseline_analysis_report.md"),
            "revised_report_output": str(output / "revised_analysis_report.md"),
            "variant_name": "base",
        }
        sandbox = Sandbox()
        report = {}
        orig["_log_score"] = lambda variant, result: report.update(result.to_dict())
        try:
            original = (
                "score",
                (await orig["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0],
            )
        except Exception as exc:  # noqa: BLE001
            original = outcome_error(exc)
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        try:
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=tuple(manifest["artifact_include_files"]),
                preserve_file_directories=manifest[
                    "artifact_preserve_file_directories"
                ],
            )
            shutil.rmtree(base, ignore_errors=True)
            await sink.restore(sandbox)
            verify.ROOT = base
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            old = os.getcwd()
            os.chdir(stage)
            try:
                verify.main()
            finally:
                os.chdir(old)
            migrated = (
                "score",
                json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
            )
            if report:
                assert (
                    json.loads((temp / "verification.json").read_text())["criteria"][0][
                        "raw_value"
                    ]
                    == report
                )
        except Exception as exc:  # noqa: BLE001
            migrated = outcome_error(exc)
        print(name, original, migrated, flush=True)
        assert original == migrated == expected, name


def linked_predictions(temp, base, output, ref):
    target = temp / "linked_predictions.csv"
    (output / "full_predictions.csv").rename(target)
    (output / "full_predictions.csv").symlink_to(target)


async def main():
    cases = [
        ("reference output", lambda t, b, o, r: None, ("score", 1.0)),
        (
            "missing predictions",
            lambda t, b, o, r: (o / "full_predictions.csv").unlink(),
            ("score", 0.0),
        ),
        ("missing root", lambda t, b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing predictions and reference",
            lambda t, b, o, r: ((o / "full_predictions.csv").unlink(), r.unlink()),
            ("score", 0.0),
        ),
        (
            "missing data",
            lambda t, b, o, r: (b / "input/analysis_data.csv").unlink(),
            ("error", "RuntimeError", ""),
        ),
        (
            "missing reference",
            lambda t, b, o, r: r.unlink(),
            ("error", "RuntimeError", ""),
        ),
        (
            "predictions directory",
            lambda t, b, o, r: as_dir(o / "full_predictions.csv"),
            ("error", "IsADirectoryError", "full_predictions.csv"),
        ),
        (
            "baseline directory",
            lambda t, b, o, r: as_dir(o / "baseline_analysis_report.md"),
            ("error", "IsADirectoryError", "baseline_analysis_report.md"),
        ),
        (
            "input directory",
            lambda t, b, o, r: as_dir(b / "input/analysis_data.csv"),
            ("error", "IsADirectoryError", "analysis_data.csv"),
        ),
        (
            "reference directory",
            lambda t, b, o, r: as_dir(r),
            ("error", "IsADirectoryError", "reference_metrics.json"),
        ),
        (
            "missing report",
            lambda t, b, o, r: (o / "baseline_analysis_report.md").unlink(),
            ("score", 0.9),
        ),
        (
            "missing reference with invalid report",
            lambda t, b, o, r: (
                r.unlink(),
                (o / "baseline_analysis_report.md").write_bytes(b"\xff"),
            ),
            ("error", "RuntimeError", ""),
        ),
        (
            "invalid report with invalid predictions",
            lambda t, b, o, r: (
                (o / "baseline_analysis_report.md").write_bytes(b"\xff"),
                (o / "full_predictions.csv").write_bytes(b"\xff"),
            ),
            ("error", "UnicodeDecodeError", ""),
        ),
        (
            "both reports directories",
            lambda t, b, o, r: (
                as_dir(o / "baseline_analysis_report.md"),
                as_dir(o / "revised_analysis_report.md"),
            ),
            ("error", "IsADirectoryError", "baseline_analysis_report.md"),
        ),
        ("linked predictions", linked_predictions, ("score", 1.0)),
    ]
    for c in cases:
        await check(*c)


if __name__ == "__main__":
    asyncio.run(main())
