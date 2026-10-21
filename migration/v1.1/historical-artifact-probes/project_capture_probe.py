import asyncio
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf
import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/visual_media/project_migration"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/visual_media/project_migration/scripts"
for name in (
    "audio_delivery.py",
    "project_check.py",
    "evaluate_remote.py",
    "native_audio.py",
    "native_batch.py",
    "rebind.py",
):
    if (source / name).read_bytes() != (task / "verify/scripts" / name).read_bytes():
        raise ValueError("Evaluator source differs: " + name)
sys.path.insert(0, str(source))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


old = load(source / "evaluate_remote.py", "project_old")
new = load(task / "verify/scripts/evaluate_remote.py", "project_new")


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def exec(self, argv, **kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0,
            stdout=stdout.decode(),
            stderr=stderr.decode(),
        )

    async def download_dir(self, src, dst):
        shutil.copytree(src, dst, dirs_exist_ok=True)

    async def upload_dir(self, src, dst):
        shutil.copytree(src, dst, dirs_exist_ok=True)

    async def read_file(self, path):
        return Path(path).read_bytes()

    async def write_file(self, path, data):
        Path(path).write_bytes(data)


def bytes_tree(path):
    return {
        p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in path.rglob("*")
        if p.is_file()
    }


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == [
        "/home/user/project_migration/celeste_symphonic_suite"
    ]
    assert manifest["artifact_include_directories"] == ["output"]
    with tempfile.TemporaryDirectory(prefix="v11-project-real-") as d:
        root = Path(d)
        base = root / "base"
        project = base / "output/migrated_project"
        project.mkdir(parents=True)
        (base / "input").mkdir()
        refs = root / "refs"
        refs.mkdir()
        t = np.arange(4410) / 44100
        signal = 0.2 * np.sin(2 * np.pi * 440 * t)
        sf.write(refs / "example.wav", signal, 44100)
        sf.write(base / "input/audio.wav", signal, 44100)
        (base / "input/thumbnail.png").write_bytes(b"png fixture")
        (base / "input/source.mid").write_bytes(b"external-midi")
        (base / "input/plugin.sf2").write_bytes(b"external-soundfont")
        (base / "input/private-not-selected").write_bytes(b"not selected")
        (base / "output/available_plugins.txt").write_text("plugin inventory")
        (base / "output/overview.png").symlink_to(base / "input/thumbnail.png")
        (base / "output/mixdown.wav").symlink_to(base / "input/audio.wav")
        (base / "output/stems").mkdir()
        (base / "output/stems/example.wav").symlink_to(base / "input/audio.wav")
        (project / "migrated_project.ardour").write_text("<Session/>")
        baseline = root / "baseline.ardour"
        baseline.write_text("<Session/>")
        (project / "internal-midi").write_bytes(b"internal-midi")
        (project / "linked-internal.mid").symlink_to("internal-midi")
        (project / "linked-external.mid").symlink_to(base / "input/source.mid")
        (project / "soundfonts").symlink_to(base / "input", target_is_directory=True)
        old.copy_project(project, root / "old-copy")
        before = bytes_tree(root / "old-copy")
        assert before["linked-internal.mid"] == before["internal-midi"]
        evidence = root / "evidence"
        original_assessment = old.evaluate_local(
            base / "output", baseline, refs, evidence, native=False
        )
        assert (
            original_assessment["project"]["passed"]
            and original_assessment["delivery"]["valid_stems"] == 1
            and original_assessment["delivery"]["mix"]["valid"]
        )
        sink = _Artifacts(root / "run")
        await sink.collect(
            Sandbox(), str(base), "base", include_directories=("output",)
        )
        assert not (sink.root / "base/input").exists()
        shutil.rmtree(base)
        await sink.restore(Sandbox())
        shutil.rmtree(evidence)
        assert (project / "linked-external.mid").is_file() and not (
            project / "linked-external.mid"
        ).is_symlink()
        new.copy_project(project, root / "new-copy")
        assert before == bytes_tree(root / "new-copy")
        new_assessment = new.evaluate_local(
            base / "output", baseline, refs, evidence, native=False
        )
        assert new_assessment == original_assessment, (
            original_assessment,
            new_assessment,
        )
        print(
            "linked files and audio: identical real evaluator assessment; native Ardour disabled"
        )
        shutil.rmtree(base / "output")
        shutil.rmtree(evidence)
        missing_old = old.evaluate_local(
            base / "output", baseline, refs, evidence, native=False
        )
        sink = _Artifacts(root / "missing-run")
        await sink.collect(
            Sandbox(), str(base), "base", include_directories=("output",)
        )
        shutil.rmtree(base)
        await sink.restore(Sandbox())
        shutil.rmtree(evidence)
        assert not (base / "output").exists()
        missing_new = new.evaluate_local(
            base / "output", baseline, refs, evidence, native=False
        )
        assert missing_old == missing_new and not missing_new["gate_passed"]
        print("missing output directory: identical real evaluator assessment")
        shutil.rmtree(base)
        shutil.rmtree(evidence)
        root_missing_old = old.evaluate_local(
            base / "output", baseline, refs, evidence, native=False
        )
        sink = _Artifacts(root / "missing-root-run")
        await sink.collect(
            Sandbox(), str(base), "base", include_directories=("output",)
        )
        (base / "output").mkdir(parents=True)
        (base / "output/stale").write_text("stale verifier file")
        await sink.restore(Sandbox())
        shutil.rmtree(evidence)
        assert not base.exists()
        root_missing_new = new.evaluate_local(
            base / "output", baseline, refs, evidence, native=False
        )
        assert (
            root_missing_old == root_missing_new and not root_missing_new["gate_passed"]
        )
        print("missing task root: identical real evaluator assessment")


asyncio.run(main())
