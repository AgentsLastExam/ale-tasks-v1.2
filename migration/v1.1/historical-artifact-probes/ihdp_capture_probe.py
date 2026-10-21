"""Compare IHDP's original evaluation with a separate-verifier capture/restore.

This uses the protected gold only in a temporary oracle scoring fixture. The
predictor and diagnostic artifacts are synthetic, not a causal estimator.
The privilege drop is simulated; real container validation is still required.
"""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import shlex
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

if os.environ.get("ALE_V11_SCIENTIFIC_SITE_PACKAGES"):
    site.addsitedir(os.environ["ALE_V11_SCIENTIFIC_SITE_PACKAGES"])

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/health_medicine/causal_ihdp_ite_estimation_6a_v1"
asset_task = Path(os.environ.get("ALE_V11_TASK_ASSET_ROOT", task)).resolve(strict=True)
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
assert actual == expected
source = source_repo / "tasks/health_medicine/causal_ihdp_ite_estimation_6a_v1"
scorer_path = source / "scripts/score_outputs.py"
assert scorer_path.read_bytes() == (task / "verify/score_outputs.py").read_bytes()
manifest = json.loads((task / "image/asset-sources.json").read_text())
for entry in manifest["assets"]:
    if entry["destination"] in {
        "verify/assets/reference/gold_output.csv",
        "verify/assets/reference/hidden_test/test.csv",
    }:
        path = asset_task / entry["destination"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["output_sha256"]

spec = importlib.util.spec_from_file_location("score_outputs", scorer_path)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("ihdp_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
names = {
    "_remote_join",
    "_as_text",
    "_run_command",
    "_shell_join",
    "_is_fixture_or_admin_output",
    "_final_score_from_raw",
    "evaluate",
}
nodes = [
    node
    for node in tree.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
]
assert {node.name for node in nodes} == names
for node in nodes:
    node.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("ihdp_capture_probe")
logger.disabled = True
original = {
    "PurePosixPath": PurePosixPath,
    "shlex": shlex,
    "logger": logger,
    "TASK_NAME": task.name,
    "score_output_bundle": scorer.score_output_bundle,
    "_log_score": lambda _result: None,
    "HARD_FAIL_SCORE": scorer.HARD_FAIL_SCORE,
    "PASS_THRESHOLD": scorer.PASS_THRESHOLD,
}
exec(compile(ast.fix_missing_locations(module), str(source / "main.py"), "exec"), original)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes().decode("utf-8")

    async def run_command(self, command, **_kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }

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
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120)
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


class FakeOS:
    def __getattr__(self, name):
        return getattr(os, name)

    def geteuid(self):
        return 0

    def chown(self, *_args, **_kwargs):
        pass


class FakeSubprocess:
    DEVNULL = subprocess.DEVNULL

    def check_output(self, args, **_kwargs):
        return str(os.getuid() if args[1] == "-u" else os.getgid())

    def run(self, *args, **kwargs):
        for key in ("user", "group", "extra_groups"):
            kwargs.pop(key, None)
        return subprocess.run(*args, **kwargs)


async def check_case(name, mutate, expected_positive):
    with tempfile.TemporaryDirectory(prefix="ihdp-capture-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output, assets = temp / "base", temp / "base/output", temp / "assets"
        output.mkdir(parents=True)
        for subdir in ("input", "software", "reference/hidden_test"):
            (assets / subdir).mkdir(parents=True)
        for rel in ("gold_output.csv", "hidden_test/test.csv"):
            src = asset_task / "verify/assets/reference" / rel
            shutil.copy2(src, assets / "reference" / rel)
            dest = base / "reference" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        shutil.copy2(task / "oracle/scoring_probe.py", output / "scoring_probe.py")
        shutil.copy2(assets / "reference/gold_output.csv", output / "oracle_gold.csv")
        (output / "predict.sh").write_text(
            '#!/bin/bash\nset -e\npython3 output/scoring_probe.py "$1" "$2"\n'
        )
        mutate(output)
        metadata = {
            "task_dir": str(base),
            "remote_output_dir": str(output),
            "predict_sh": str(output / "predict.sh"),
            "reference_dir": str(base / "reference"),
            "hidden_test_dir": str(base / "reference/hidden_test"),
            "hidden_test_file": str(base / "reference/hidden_test/test.csv"),
            "gold_output_file": str(base / "reference/gold_output.csv"),
            "output_csv": str(output / "output.csv"),
            "artifacts_dir": str(output / "artifacts"),
        }
        sandbox = Sandbox()
        config = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        try:
            await sink.collect(
                sandbox,
                str(output),
                "output",
                excludes=tuple(config["artifact_excludes"]),
                allow_missing=config.get("artifact_allow_missing", False),
            )
            capture_error = None
        except Exception as exc:
            capture_error = ("error", type(exc).__name__)
        original_score = (await original["evaluate"](SimpleNamespace(metadata=metadata), sandbox))[
            0
        ]
        if capture_error is None:
            shutil.rmtree(base, ignore_errors=True)
            await sink.restore(sandbox)
            verify.ROOT, verify.OUTPUT, verify.ASSETS = base, output, assets
            verify.os, verify.subprocess = FakeOS(), FakeSubprocess()
            try:
                migrated = ("score", verify.evaluate())
            except Exception as exc:
                migrated = ("error", type(exc).__name__)
        else:
            migrated = capture_error
        source_result = ("score", original_score)
        print(f"{name}: original={source_result}, ALE={migrated}", flush=True)
        assert (original_score > 0.99) if expected_positive else (original_score == 0.0)
        return migrated == source_result


def append(output, command):
    with (output / "predict.sh").open("a") as stream:
        stream.write(command + "\n")


async def main():
    cases = [
        ("oracle scoring fixture", lambda _o: None, True),
        ("predictor exits nonzero after output", lambda o: append(o, "exit 3"), True),
        ("missing predictor", lambda o: (o / "predict.sh").unlink(), False),
        ("missing artifact root", lambda o: shutil.rmtree(o), False),
        ("artifacts is a file", lambda o: (o / "artifacts").write_text("x"), False),
        (
            "stale diagnostic is a directory",
            lambda o: (o / "artifacts/model_selection.csv").mkdir(parents=True),
            False,
        ),
        (
            "generated diagnostic is a directory",
            lambda o: append(
                o,
                "rm output/artifacts/model_selection.csv; "
                "mkdir output/artifacts/model_selection.csv",
            ),
            False,
        ),
        (
            "generated notes is a directory",
            lambda o: append(
                o, "rm output/artifacts/run_notes.txt; mkdir output/artifacts/run_notes.txt"
            ),
            False,
        ),
        ("invalid UTF-8 output", lambda o: append(o, "printf '\\377' > output/output.csv"), False),
    ]
    results = [await check_case(*case) for case in cases]
    if not all(results) and "--observe-differences" not in sys.argv:
        raise AssertionError(f"{results.count(False)} IHDP comparisons differed")


if __name__ == "__main__":
    asyncio.run(main())
