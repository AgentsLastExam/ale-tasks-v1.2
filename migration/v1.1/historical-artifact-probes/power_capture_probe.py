"""Compare v1.1 power-feeder scoring and ALE selected-artifact capture.

Run with ALE_V11_SOURCE_REPO and ALE_V11_ENGINE_REPO set, and the pinned
Task inputs and protected reference staged locally. Scratch data stays in RAM.
"""

import ast
import asyncio
import hashlib
import importlib.util
import inspect
import json
import logging
import math
import os
import shlex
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

task = repo / "tasks/engineering/power_10kv_feeder_reliability_001"
source = source_repo / "tasks/engineering/power_10kv_feeder_reliability_001"
inventory = json.loads((repo / "migration/v1.1/inventory.json").read_text())
assert (
    subprocess.check_output(
        ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
    ).strip()
    == inventory["source_commit"]
)
assert (source / "scripts/verify_reliability_indices.py").read_bytes() == (
    task / "verify/score.py"
).read_bytes()
reference = task / "verify/assets/reliability_indices.normal-affine-v2.1.0.json"
assert (
    hashlib.sha256(reference.read_bytes()).hexdigest()
    == "688cea28b6fa7f6c6fd4253659ee783228b25d0429eaa7f585dba1993bf717cd"
)
spec = importlib.util.spec_from_file_location("score", task / "verify/score.py")
scorer = importlib.util.module_from_spec(spec)
sys.modules["score"] = scorer
spec.loader.exec_module(scorer)
for relative, expected_md5 in scorer.EXPECTED_INPUT_MD5S.items():
    with (task / "image/assets" / relative).open("rb") as stream:
        assert hashlib.file_digest(stream, "md5").hexdigest() == expected_md5
spec = importlib.util.spec_from_file_location("power_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
names = {"_run_command", "_parse_json_stdout", "evaluate"}
definitions = [
    x
    for x in tree.body
    if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name in names
]
assert {x.name for x in definitions} == names
for x in definitions:
    x.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        *definitions,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("power-probe")
logger.disabled = True
namespace = {
    "inspect": inspect,
    "json": json,
    "shlex": shlex,
    "math": math,
    "logger": logger,
    "REFERENCE_FILENAME": reference.name,
    "_read_script": lambda name: (source / "scripts" / name).read_text(),
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self, base):
        self.interface = self
        self.base = base
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, text):
        Path(path).write_text(text)

    async def run_command(self, command, **kwargs):
        argv = shlex.split(command)
        assert argv.pop(0) == "python"
        argv.insert(0, sys.executable)
        p = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, err = await asyncio.wait_for(p.communicate(), timeout=30)
        self.original_payload = json.loads(out)
        return {
            "return_code": p.returncode,
            "stdout": out.decode(),
            "stderr": err.decode(),
        }

    async def exec(self, argv, **kwargs):
        if argv[:3] == ["rm", "-rf", "--"]:
            name = argv[3]
            if name in self.stages:
                path = Path(self.stages.pop(name))
            else:
                path = Path(name)
                assert path == self.base
            if path != self.base:
                assert path.parent == Path("/dev/shm") and path.name.startswith(
                    "ale-artifact-"
                )
            if path.exists():
                shutil.rmtree(path)
            return SimpleNamespace(ok=True, stdout="", stderr="")
        staging = len(argv) > 2 and argv[1] == "-c" and "ale-artifact-" in argv[2]
        if staging:
            argv = [*argv]
            argv[2] = argv[2].replace("dir='/tmp'", "dir='/dev/shm'")
        p = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, err = await asyncio.wait_for(p.communicate(), timeout=30)
        if staging and p.returncode == 0:
            payload = json.loads(out)
            actual = payload["stage"]
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            payload["stage"] = guest
            out = json.dumps(payload).encode()
        return SimpleNamespace(
            ok=p.returncode == 0, stdout=out.decode(), stderr=err.decode()
        )

    async def download_dir(self, src, dst):
        shutil.copytree(self.stages.get(src, src), dst, dirs_exist_ok=True)

    async def upload_dir(self, src, dst):
        shutil.copytree(src, dst, dirs_exist_ok=True)

    async def read_file(self, path):
        return Path(path).read_bytes()


manifest = yaml.safe_load((task / "task.yaml").read_text())
includes = tuple(manifest["artifact_include_files"])
preserve = manifest["artifact_preserve_file_directories"]


async def main():
    with tempfile.TemporaryDirectory(prefix="power-parity-", dir="/dev/shm") as d:
        temp = Path(d)
        pristine = temp / "pristine"
        shutil.copytree(task / "image/assets/input", pristine)
        for case in [
            "exact",
            "partial",
            "gate",
            "missing-output",
            "invalid-json",
            "output-directory",
            "changed-input",
            "missing-input",
            "missing-reference",
            "invalid-reference",
            "symlink-output",
        ]:
            case_dir = temp / case
            case_dir.mkdir()
            base = case_dir / "base"
            (base / "output").mkdir(parents=True)
            shutil.copytree(pristine, base / "input")
            candidate = base / "output/reliability_indices.json"
            shutil.copyfile(reference, candidate)
            refdir = case_dir / "reference"
            refdir.mkdir()
            ref = refdir / reference.name
            shutil.copyfile(reference, ref)
            if case == "partial":
                data = json.loads(candidate.read_text())
                data["SAIFI_F"] = float(data["SAIFI_F"]) * 2 + 1
                candidate.write_text(json.dumps(data))
            elif case == "gate":
                data = json.loads(candidate.read_text())
                data["data_quality"]["assessment_scope"] = "incorrect"
                candidate.write_text(json.dumps(data))
            elif case == "missing-output":
                candidate.unlink()
            elif case == "invalid-json":
                candidate.write_text("{broken")
            elif case == "output-directory":
                candidate.unlink()
                candidate.mkdir()
            elif case == "changed-input":
                (base / "input/params.json").write_text("{}")
            elif case == "missing-input":
                (base / "input/params.json").unlink()
            elif case == "missing-reference":
                ref.unlink()
            elif case == "invalid-reference":
                ref.write_text("{}")
            elif case == "symlink-output":
                target = base / "output/linked.json"
                candidate.rename(target)
                candidate.symlink_to("linked.json")
            cfg = SimpleNamespace(
                metadata={
                    "variant_name": "base",
                    "output_file": str(candidate),
                    "reference_dir": str(refdir),
                }
            )
            sandbox = Sandbox(base)
            namespace["EVAL_TMP_DIR"] = str(case_dir / "eval")
            try:
                original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
            except RuntimeError as exc:
                original = ("error", type(exc).__name__)
            try:
                sink = _Artifacts(case_dir / "run")
                await sink.collect(
                    sandbox,
                    str(base),
                    "base",
                    includes=includes,
                    preserve_file_directories=preserve,
                )
                await sink.restore(sandbox)
                os.environ["ALE_VERIFICATION_PATH"] = str(
                    case_dir / "verification.json"
                )
                os.environ["ALE_VERDICT_PATH"] = str(case_dir / "rewards.json")
                verify.BASE = base
                verify.REFERENCE = ref
                verify.main()
                migrated = (
                    "score",
                    json.loads((case_dir / "rewards.json").read_text())["rewards"][
                        "overall"
                    ],
                )
                record = json.loads((case_dir / "verification.json").read_text())
                assert record["criteria"][0]["raw_value"] == sandbox.original_payload, (
                    case
                )
                if case == "exact":
                    assert sandbox.original_payload["reason"] == "ok"
                if case == "changed-input":
                    assert sandbox.original_payload["reason"].startswith("input_md5:")
                if case == "missing-input":
                    assert sandbox.original_payload["reason"].startswith(
                        "missing_input:"
                    )
            except RuntimeError as exc:
                migrated = ("error", type(exc).__name__)
            assert original == migrated, (case, original, migrated)
            if case == "partial":
                assert original[0] == "score" and 0 < original[1] < 1
            elif case in {"missing-reference", "invalid-reference"}:
                assert original == ("error", "RuntimeError")
            elif case in {"gate", "missing-output", "invalid-json", "output-directory"}:
                assert original == ("score", 0.0)
            else:
                assert original == ("score", 1.0)
            print(case, original, flush=True)


asyncio.run(main())
