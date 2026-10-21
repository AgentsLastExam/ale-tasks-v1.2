"""Compare v1.1 generator grading with ALE's separate-verifier capture."""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/cp_test_gen_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/computing_math/cp_test_gen_1"
original_wrapper = source / "scripts/run_judge_wrapper.sh"
migrated_wrapper = task / "verify/run_judge_wrapper.sh"
if original_wrapper.read_bytes() != migrated_wrapper.read_bytes():
    raise ValueError("Judge wrapper differs from the frozen release")

spec = importlib.util.spec_from_file_location(
    "cp_test_gen_verify", task / "verify/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
names = {"_parse_verdicts", "_compute_score", "evaluate"}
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
        ),
        *functions,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("cp_test_gen_capture_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "_read_script": lambda name: (source / "scripts" / name).read_text(),
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102

JUDGE = """#!/bin/bash
set -e
g++ gen.cpp -o gen_bin
echo "Judging submissions"
value=$(./gen_bin) || exit 1
printf 'j: AC\\ni: AC\\na: WA\\nc: TLE\\ng: WA/AC\\n' > verdicts.txt
if [ "$value" = "all" ]; then
  printf 'e: WA\\nf: WA\\nh: WA\\nb: WA\\nd: WA\\n' >> verdicts.txt
fi
"""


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

    async def run_command(self, command, **kwargs):
        process = await asyncio.create_subprocess_shell(
            command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return {
            "return_code": process.returncode,
            "stdout": stdout.decode(),
            "stderr": stderr.decode(),
        }

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, data):
        Path(path).write_text(data)

    async def read_file(self, path):
        return Path(path).read_text()

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="cp-test-gen-case-") as directory:
        temp = Path(directory)
        base = temp / "default"
        output = base / "output"
        output.mkdir(parents=True)
        (output / "gen.cpp").write_text("int main() { return 0; }\n")
        reference = temp / "references"
        reference.mkdir()
        (reference / "unused.cpp").write_text("int main() { return 0; }\n")
        (reference / "judge.sh").write_text(JUDGE)
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_file": str(output / "gen.cpp"),
                "remote_output_dir": str(output),
                "reference_dir": str(reference),
            }
        )
        namespace["EVAL_TMP_DIR"] = str(temp / "original-eval")
        sandbox = Sandbox()
        original = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=("output/gen.cpp",))
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "stale.txt").exists()
        old_env = {
            key: os.environ.get(key)
            for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.REFERENCE = reference
            verify.WRAPPER = migrated_wrapper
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


def all_verdicts(_base, output, _reference):
    (output / "gen.cpp").write_text('#include <cstdio>\nint main() { puts("all"); }\n')


def output_is_file(_base, output, _reference):
    shutil.rmtree(output)
    output.write_text("not a directory")


def generator_is_directory(_base, output, _reference):
    path = output / "gen.cpp"
    path.unlink()
    path.mkdir()


def linked_generator(base, output, _reference):
    path = output / "gen.cpp"
    target = base / "saved.cpp"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/cp_test_gen_1/default"]
    assert manifest["artifact_include_files"] == ["output/gen.cpp"]
    cases = [
        ("partial verdicts", lambda b, o, r: None, 0.5),
        ("all verdicts", all_verdicts, 1.0),
        (
            "malformed generator",
            lambda b, o, r: (o / "gen.cpp").write_text("invalid"),
            0.0,
        ),
        ("missing generator", lambda b, o, r: (o / "gen.cpp").unlink(), 0.0),
        ("missing output directory", lambda b, o, r: shutil.rmtree(o), 0.0),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), 0.0),
        ("output is a file", output_is_file, 0.0),
        ("generator is a directory", generator_is_directory, 0.0),
        ("linked generator and unrelated broken link", linked_generator, 0.5),
        ("missing judge", lambda b, o, r: (r / "judge.sh").unlink(), 0.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
