"""Compare v1.1 CFR evaluation with ALE selected-artifact capture.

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

task = repo / "tasks/computing_math/cfr_game_theory_equilibrium"
source = source_repo / "tasks/computing_math/cfr_game_theory_equilibrium"
assert (
    subprocess.check_output(
        ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
    ).strip()
    == json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
)
assert (source / "scripts/score_outputs.py").read_bytes() == (
    task / "verify/score_outputs.py"
).read_bytes()
manifest = json.loads((task / "image/asset-sources.json").read_text())
reference = next(
    x for x in manifest["assets"] if x["destination"] == "verify/assets/results.json"
)
assert (
    hashlib.sha256((task / reference["destination"]).read_bytes()).hexdigest()
    == reference["sha256"]
)
assert (
    hashlib.sha256((task / "oracle/assets/results.json").read_bytes()).hexdigest()
    == manifest["oracle_telemetry"]["reproduced_output_sha256"]
)
spec = importlib.util.spec_from_file_location(
    "score_outputs", source / "scripts/score_outputs.py"
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("cfr_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
tree = ast.parse((source / "main.py").read_text())
nodes = [
    x for x in tree.body if isinstance(x, ast.AsyncFunctionDef) and x.name == "evaluate"
]
assert len(nodes) == 1
nodes[0].decorator_list = []
mod = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        *nodes,
    ],
    type_ignores=[],
)
logger = logging.getLogger("cfr-probe")
logger.disabled = True
orig = {"logger": logger, "score_outputs": scorer, "json": json}
exec(compile(ast.fix_missing_locations(mod), str(source / "main.py"), "exec"), orig)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    def __init__(self):
        self.stages = {}

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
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


async def check(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="cfr-parity-", dir="/dev/shm") as d:
        temp = Path(d)
        base = temp / "base"
        output = base / "output"
        output.mkdir(parents=True)
        result = output / "results.json"
        shutil.copyfile(task / "oracle/assets/results.json", result)
        mutate(temp, base, result)
        sandbox = Sandbox()
        try:
            original = (
                "score",
                (
                    await orig["evaluate"](
                        SimpleNamespace(metadata={"output_file": str(result)}), sandbox
                    )
                )[0],
            )
        except Exception as exc:  # noqa: BLE001
            original = ("error", type(exc).__name__)
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        try:
            await sink.collect(
                sandbox,
                str(base),
                "base",
                includes=tuple(manifest["artifact_include_files"]),
            )
            shutil.rmtree(base, ignore_errors=True)
            await sink.restore(sandbox)
            verify.OUTPUT = result
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.main()
            migrated = (
                "score",
                json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
            )
        except Exception as exc:  # noqa: BLE001
            migrated = ("error", type(exc).__name__)
        print(name, original, migrated, flush=True)
        assert original == migrated == expected, name


def replace_field(path, key, value):
    data = json.loads(path.read_text())
    data[key] = value
    path.write_text(json.dumps(data))


def directory(temp, base, result):
    result.unlink()
    result.mkdir()


def symlink(temp, base, result):
    dest = temp / "linked.json"
    result.rename(dest)
    result.symlink_to(dest)


def dangling(temp, base, result):
    result.unlink()
    result.symlink_to(temp / "absent.json")


async def main():
    cases = [
        ("historical solver", lambda t, b, p: None, ("score", 1.0)),
        (
            "original reference",
            lambda t, b, p: shutil.copyfile(task / "verify/assets/results.json", p),
            ("score", 0.67),
        ),
        ("tier2 fails", lambda t, b, p: replace_field(p, "tier2", {}), ("score", 0.33)),
        ("tier3 fails", lambda t, b, p: replace_field(p, "tier3", {}), ("score", 0.67)),
        ("tier1 fails", lambda t, b, p: replace_field(p, "tier1", {}), ("score", 0.0)),
        ("empty", lambda t, b, p: p.write_bytes(b""), ("score", 0.0)),
        ("invalid JSON", lambda t, b, p: p.write_bytes(b"{"), ("score", 0.0)),
        ("invalid UTF8", lambda t, b, p: p.write_bytes(b"\xff"), ("score", 0.0)),
        (
            "BOM",
            lambda t, b, p: p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes()),
            ("score", 1.0),
        ),
        ("array JSON", lambda t, b, p: p.write_text("[]"), ("error", "AttributeError")),
        ("missing", lambda t, b, p: p.unlink(), ("score", 0.0)),
        ("directory", directory, ("score", 0.0)),
        ("missing root", lambda t, b, p: shutil.rmtree(b), ("score", 0.0)),
        ("symlink", symlink, ("score", 1.0)),
        ("dangling symlink", dangling, ("score", 0.0)),
    ]
    for c in cases:
        await check(*c)


if __name__ == "__main__":
    asyncio.run(main())
