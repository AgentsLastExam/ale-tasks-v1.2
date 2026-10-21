"""Compare v1.1 Chisel scoring with ALE separate-verifier artifacts."""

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
task = repo / "tasks/engineering/chisel_verilog_alignment_seq_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/engineering/chisel_verilog_alignment_seq_1"
tree = ast.parse((source / "main.py").read_text())
score_tree = ast.parse((task / "verify/score.py").read_text())
original_score = next(
    node
    for node in tree.body
    if isinstance(node, ast.FunctionDef) and node.name == "_score"
)
migrated_score = next(
    node
    for node in score_tree.body
    if isinstance(node, ast.FunctionDef) and node.name == "_score"
)
if ast.dump(original_score, include_attributes=False) != ast.dump(
    migrated_score, include_attributes=False
):
    raise ValueError("Chisel scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score", task / "verify/score.py")
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location(
    "chisel_verify", task / "verify/verify.py"
)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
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
logger = logging.getLogger("chisel_capture_probe")
logger.disabled = True
namespace = {"logger": logger, "json": json, "_score": scorer._score}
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

    async def read_bytes(self, path):
        return Path(path).read_bytes()


async def check_case(name, mutate, expected_outcome):
    with tempfile.TemporaryDirectory(prefix="chisel-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/answer.json"
        output.parent.mkdir(parents=True)
        reference = temp / "reference.json"
        if name.startswith("release oracle"):
            fixture = Path(os.environ["ALE_CHISEL_REFERENCE_JSON"])
            expected_sha256 = json.loads((task / "image/asset-sources.json").read_text())[
                "reference_members"
            ]["answer.json"]
            assert hashlib.sha256(fixture.read_bytes()).hexdigest() == expected_sha256
            shutil.copyfile(fixture, output)
            shutil.copyfile(fixture, reference)
        else:
            answer = {
                "target_signal": "stateReg == 2'h2",
                "target_location_in_optimized_sv": "fixture",
                "chisel_sources": ["Fifo.scala:1:2", "Fifo.scala:3:4"],
            }
            output.write_text(json.dumps(answer))
            reference.write_text(json.dumps(answer))
        mutate(base, output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_file": str(output),
                "reference_file": str(reference),
                "variant_name": "base",
            }
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:  # noqa: BLE001
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=("output/answer.json",))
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
        assert original == migrated == expected_outcome, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})")


def change_signal(_base, output, _reference):
    answer = json.loads(output.read_text())
    answer["target_signal"] = "wrong"
    output.write_text(json.dumps(answer))


def change_source(_base, output, _reference):
    answer = json.loads(output.read_text())
    answer["chisel_sources"] = ["Fifo.scala:5:6"]
    output.write_text(json.dumps(answer))


def output_is_directory(_base, output, _reference):
    output.unlink()
    output.mkdir()


def linked_output(base, output, _reference):
    target = base / "saved-answer.json"
    output.rename(target)
    output.symlink_to(target)
    (output.parent / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/chisel_verilog_alignment_seq_1/base"]
    assert manifest["artifact_include_files"] == ["output/answer.json"]
    cases = [
        ("valid answer", lambda b, o, r: None, ("score", 1.0)),
        ("wrong signal", change_signal, ("score", 0.9)),
        ("wrong source", change_source, ("score", 0.2)),
        ("missing answer", lambda b, o, r: o.unlink(), ("score", 0.0)),
        (
            "missing output directory",
            lambda b, o, r: shutil.rmtree(o.parent),
            ("score", 0.0),
        ),
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        ("answer is directory", output_is_directory, ("score", 0.0)),
        ("missing reference", lambda b, o, r: r.unlink(), ("score", 0.0)),
        ("invalid output JSON", lambda b, o, r: o.write_text("{"), ("score", 0.0)),
        (
            "invalid output UTF-8",
            lambda b, o, r: o.write_bytes(b"\xff"),
            ("score", 0.0),
        ),
        ("invalid reference JSON", lambda b, o, r: r.write_text("{"), ("score", 0.0)),
        (
            "malformed reference contract",
            lambda b, o, r: r.write_text("{}"),
            ("error", "KeyError"),
        ),
        (
            "answer starts with BOM",
            lambda b, o, r: o.write_bytes(b"\xef\xbb\xbf" + o.read_bytes()),
            ("score", 1.0),
        ),
        ("linked answer and unrelated broken link", linked_output, ("score", 1.0)),
    ]
    if os.environ.get("ALE_CHISEL_REFERENCE_JSON"):
        cases[:0] = [
            ("release oracle full", lambda b, o, r: None, ("score", 1.0)),
            ("release oracle wrong signal", change_signal, ("score", 0.9)),
            ("release oracle wrong source", change_source, ("score", 0.2)),
        ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
