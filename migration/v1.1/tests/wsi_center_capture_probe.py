"""Compare WSI center-point v1.1 scoring with separate ALE artifact restore."""

import ast
import asyncio
import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/health_medicine/wsi_tumor_localization_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
source_file = "tasks/health_medicine/wsi_tumor_localization_1/main.py"
source_text = subprocess.check_output(
    ["git", "-C", str(source_repo), "show", f"{expected}:{source_file}"], text=True
)
manifest = json.loads((task / "image/asset-sources.json").read_text())
asset_task = Path(os.environ.get("ALE_V11_WSI_ASSET_TASK", task)).resolve(strict=True)
for name, digest in manifest["reference_files"].items():
    assert hashlib.sha256((asset_task / "verify/assets" / name).read_bytes()).hexdigest() == digest
assert (
    hashlib.sha256((asset_task / "oracle/assets/prediction.json").read_bytes()).hexdigest()
    == manifest["oracle_sha256"]
)

source_tree = ast.parse(source_text)
score_tree = ast.parse((task / "verify/score.py").read_text())
names = {
    "_number",
    "_score_center_point",
    "_parse_annotation_polygon",
    "_point_in_polygon",
    "_distance_to_polygon",
    "_distance_to_segment",
}


def functions(tree, requested):
    result = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in requested
    }
    assert set(result) == requested
    return result


source_functions = functions(source_tree, names | {"evaluate"})
target_functions = functions(score_tree, names)
for name in names:
    assert ast.dump(source_functions[name], include_attributes=False) == ast.dump(
        target_functions[name], include_attributes=False
    )
source_functions["evaluate"].decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        *source_functions.values(),
    ],
    type_ignores=[],
)
original = {"json": json, "math": math, "ElementTree": ElementTree}
exec(compile(ast.fix_missing_locations(module), f"{expected}:{source_file}", "exec"), original)  # noqa: S102
spec = importlib.util.spec_from_file_location("score", task / "verify/score.py")
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("wsi_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        # CUA's native session read_file delegates to interface.read_text.
        return Path(path).read_bytes().decode("utf-8")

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
            payload = json.loads(stdout)
            actual_path = payload["stage"] if isinstance(payload, dict) else payload
            guest_path = "/tmp/" + Path(actual_path).name
            self.stages[guest_path] = actual_path
            if isinstance(payload, dict):
                payload["stage"] = guest_path
                stdout = json.dumps(payload).encode()
            else:
                stdout = json.dumps(guest_path).encode()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(self.stages.get(source_path, source_path), target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="wsi-center-capture-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, output, reference = temp / "base", temp / "base/output", temp / "reference"
        shutil.copytree(asset_task / "oracle/assets", output)
        shutil.copytree(asset_task / "verify/assets", reference)
        prediction = output / "prediction.json"
        mutate(temp, base, output, reference, prediction)
        metadata = {
            "task_kind": "center_point",
            "output_file": str(prediction),
            "reference_file": str(reference / "ground_truth.json"),
            "annotation_file": str(reference / "tumor_001.xml"),
        }
        sandbox = Sandbox()
        source_score = (await original["evaluate"](SimpleNamespace(metadata=metadata), sandbox))[0]
        config = yaml.safe_load((task / "task.yaml").read_text())
        assert config["verify"]["environment_mode"] == "separate"
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=tuple(config["artifact_include_files"])
        )
        shutil.rmtree(base, ignore_errors=True)
        await sink.restore(sandbox)
        verify.OUTPUT, verify.ASSETS = prediction, reference
        os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
        verify.main()
        migrated_score = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        print(f"{name}: original={source_score}, ALE={migrated_score}", flush=True)
        return source_score == migrated_score == expected_score


def synthetic(x, y, tolerance=100):
    def mutate(_temp, _base, _output, reference, prediction):
        (reference / "ground_truth.json").write_text(json.dumps({"tolerance_pixels": tolerance}))
        (reference / "tumor_001.xml").write_text(
            '<Annotation><Coordinate X="0" Y="0"/><Coordinate X="100" Y="0"/>'
            '<Coordinate X="100" Y="100"/><Coordinate X="0" Y="100"/></Annotation>'
        )
        prediction.write_text(json.dumps({"x": x, "y": y}))

    return mutate


def as_directory(_temp, _base, _output, _reference, prediction):
    prediction.unlink()
    prediction.mkdir()


def linked_prediction(temp, _base, output, _reference, prediction):
    target = temp / "linked-prediction.json"
    prediction.rename(target)
    prediction.symlink_to(target)
    (output / "unselected").symlink_to("missing")


async def main():
    cases = [
        ("historical prediction", lambda t, b, o, r, p: None, 1.0),
        ("missing prediction", lambda t, b, o, r, p: p.unlink(), 0.0),
        ("missing task root", lambda t, b, o, r, p: shutil.rmtree(b), 0.0),
        ("invalid JSON", lambda t, b, o, r, p: p.write_text("invalid"), 0.0),
        ("UTF-8 BOM", lambda t, b, o, r, p: p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes()), 0.0),
        ("prediction is a directory", as_directory, 0.0),
        ("missing reference", lambda t, b, o, r, p: (r / "ground_truth.json").unlink(), 0.0),
        ("missing annotation", lambda t, b, o, r, p: (r / "tumor_001.xml").unlink(), 0.0),
        ("inside synthetic polygon", synthetic(50, 50), 1.0),
        ("half-tolerance distance", synthetic(150, 50), 0.5),
        ("outside tolerance", synthetic(250, 50), 0.0),
        ("zero tolerance", synthetic(150, 50, 0), 0.0),
        ("non-finite coordinate", synthetic(float("nan"), 50), 0.0),
        ("linked prediction", linked_prediction, 1.0),
    ]
    results = [await check_case(*case) for case in cases]
    if not all(results):
        raise AssertionError(f"{results.count(False)} WSI center-point comparisons differed")


if __name__ == "__main__":
    asyncio.run(main())
