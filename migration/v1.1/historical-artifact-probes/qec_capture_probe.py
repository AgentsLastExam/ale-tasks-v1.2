"""Compare v1.1 QEC scoring with ALE's selected artifact capture."""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import posixpath
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy
import scipy
import stim
import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

assert (stim.__version__, scipy.__version__, numpy.__version__) == ("1.15.0", "1.18.1", "2.5.4")
repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/computing_math/clustered_cyclic_code_circuit_level_simulation"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/computing_math/clustered_cyclic_code_circuit_level_simulation"
for module_name in ("circuit_contract", "score_logical_error_rates"):
    path = task / "verify" / (module_name + ".py")
    assert path.read_bytes() == (source / "scripts" / path.name).read_bytes()
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
contract = sys.modules["circuit_contract"]
scorer = sys.modules["score_logical_error_rates"]
spec = importlib.util.spec_from_file_location("qec_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
entry = next(
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
)
entry.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        entry,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("qec_capture_probe")
logger.disabled = True
namespace = {
    "hashlib": hashlib,
    "json": json,
    "posixpath": posixpath,
    "logger": logger,
    "circuit_signature": contract.circuit_signature,
    "score_logical_error_rates_bytes": scorer.score_logical_error_rates_bytes,
    "_log_result": lambda *args: None,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def exec(self, argv, **kwargs):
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
            actual = json.loads(stdout)
            guest = "/tmp/" + Path(actual).name
            self.stages[guest] = actual
            stdout = json.dumps(guest).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def download_dir(self, source, target):
        shutil.copytree(self.stages.get(source, source), target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_outcome, includes):
    with tempfile.TemporaryDirectory(prefix="qec-case-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, reference = temp / "base", temp / "reference"
        output = base / "output"
        (output / "circuits").mkdir(parents=True)
        (output / "source").mkdir()
        reference.mkdir()
        for name_ref in ("logical_error_rates_3codes.csv", "stage1_manifest.json"):
            shutil.copyfile(task / "verify/assets" / name_ref, reference / name_ref)
        shutil.copyfile(
            reference / "logical_error_rates_3codes.csv", output / "logical_error_rates_3codes.csv"
        )
        (output / "simulation_manifest.json").write_text(
            json.dumps({"sampling_seeds": list(range(60))})
        )
        (output / "source/simulate.py").write_text("print('synthetic fixture')\n")
        circuit = "R 0\nM 0\nDETECTOR rec[-1]\nOBSERVABLE_INCLUDE(0) rec[-1]\n"
        for index in range(60):
            (output / f"circuits/row_{index:03}.stim").write_text(circuit)
        scripts = temp / "scripts"
        scripts.mkdir()
        signature_file = scripts / "circuit_signatures.json"
        signature_file.write_text(json.dumps([contract.circuit_signature(circuit)] * 60))
        mutate(temp, base, output, reference)
        namespace["SCRIPTS_DIR"] = scripts
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "output_csv": str(output / "logical_error_rates_3codes.csv"),
                "reference_csv": str(reference / "logical_error_rates_3codes.csv"),
                "remote_output_dir": str(output),
            }
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=includes, preserve_file_directories=True
        )
        shutil.rmtree(base, ignore_errors=True)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists()
        assert not (output / "unrelated").exists()
        verify.ROOT, verify.REFERENCE, verify.SIGNATURES = base, reference, signature_file
        try:
            migrated = ("score", verify.evaluate())
        except Exception as exc:
            migrated = ("error", type(exc).__name__)
        assert original == migrated == expected_outcome, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})", flush=True)


def directory_candidate(_temp, _base, output, _reference):
    path = output / "logical_error_rates_3codes.csv"
    path.unlink()
    path.mkdir()


def directory_manifest(_temp, _base, output, _reference):
    path = output / "simulation_manifest.json"
    path.unlink()
    path.mkdir()


def directory_circuit(_temp, _base, output, _reference):
    path = output / "circuits/row_000.stim"
    path.unlink()
    path.mkdir()


def invalid_reference_table(_temp, _base, _output, reference):
    payload = b"bad reference"
    (reference / "logical_error_rates_3codes.csv").write_bytes(payload)
    path = reference / "stage1_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["reference_csv_sha256"] = hashlib.sha256(payload).hexdigest()
    path.write_text(json.dumps(manifest))


def linked_circuit(temp, _base, output, _reference):
    path = output / "circuits/row_000.stim"
    target = temp / "linked.stim"
    path.rename(target)
    path.symlink_to(target)
    (output / "unrelated").symlink_to("missing")


def unrelated_output(_temp, _base, output, _reference):
    with (output / "unrelated").open("wb") as stream:
        stream.truncate(16 * 1024 * 1024)


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == [
        "/home/user/clustered_cyclic_code_circuit_level_simulation/base"
    ]
    assert manifest["artifact_preserve_file_directories"] is True
    includes = tuple(manifest["artifact_include_files"])
    assert len(includes) == 63
    cases = [
        ("valid table and synthetic circuits", lambda t, b, o, r: None, ("score", 1.0)),
        (
            "invalid table",
            lambda t, b, o, r: (o / "logical_error_rates_3codes.csv").write_text("bad"),
            ("score", 0.0),
        ),
        (
            "duplicate seeds",
            lambda t, b, o, r: (o / "simulation_manifest.json").write_text(
                json.dumps({"sampling_seeds": [1] * 60})
            ),
            ("score", 0.0),
        ),
        ("missing output directory", lambda t, b, o, r: shutil.rmtree(o), ("score", 0.0)),
        ("missing task root", lambda t, b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing reference",
            lambda t, b, o, r: (r / "logical_error_rates_3codes.csv").unlink(),
            ("error", "RuntimeError"),
        ),
        ("candidate is directory", directory_candidate, ("error", "RuntimeError")),
        (
            "missing reference manifest",
            lambda t, b, o, r: (r / "stage1_manifest.json").unlink(),
            ("error", "RuntimeError"),
        ),
        (
            "invalid reference manifest",
            lambda t, b, o, r: (r / "stage1_manifest.json").write_text("{"),
            ("error", "RuntimeError"),
        ),
        ("invalid reference table", invalid_reference_table, ("error", "RuntimeError")),
        (
            "missing simulation manifest",
            lambda t, b, o, r: (o / "simulation_manifest.json").unlink(),
            ("score", 0.0),
        ),
        ("simulation manifest is directory", directory_manifest, ("score", 0.0)),
        (
            "missing circuit",
            lambda t, b, o, r: (o / "circuits/row_000.stim").unlink(),
            ("score", 0.0),
        ),
        ("circuit is directory", directory_circuit, ("score", 0.0)),
        (
            "invalid circuit UTF-8",
            lambda t, b, o, r: (o / "circuits/row_000.stim").write_bytes(b"\xff"),
            ("score", 0.0),
        ),
        (
            "empty simulator source",
            lambda t, b, o, r: (o / "source/simulate.py").write_text(" "),
            ("score", 0.0),
        ),
        ("linked circuit and unrelated link", linked_circuit, ("score", 1.0)),
        ("unrelated large output", unrelated_output, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case, includes)


if __name__ == "__main__":
    asyncio.run(main())
