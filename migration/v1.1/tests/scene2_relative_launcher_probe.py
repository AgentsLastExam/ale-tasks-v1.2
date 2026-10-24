"""Test relative bundle relocation with stubs or explicitly supplied image scripts.

Supply both --launcher and --runner to exercise the inspected integration image's
actual bytes. No image data, privileged reads, or VM is needed for the stub case.
"""

import argparse
import grp
import hashlib
import os
import pwd
import shutil
import subprocess
import tempfile
from pathlib import Path

SETUP = Path(__file__).resolve().parents[3] / "tasks/psychology_neuro/scene2_resample/setup/run.sh"
LAUNCH_HASH = "b0f8ec55db731098f07717e87170fd893b9b7eadd53fb833e876adcbe9834ba3"
RUN_HASH = "6f6e750bb9bbe4be5ad3a753d89fb5acba59464039d61be7420656737fc8c5a0"
IMAGE = "slicer_5.0.3_20221025.simg"
LAUNCH_STUB = b'''#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$DIR/computer_use_benchmark_bundle/run_scene.sh" "scene2_resample" "$@"
'''
RUN_STUB = b'''#!/usr/bin/env bash
set -euo pipefail
bundle_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[[ "$1" == scene2_resample && "$2" == --dry-run ]]
test -f "$bundle_dir/containers/slicer_5.0.3_20221025.simg"
printf '%s\\n' "$bundle_dir/task:/task" "$bundle_dir/containers/slicer_5.0.3_20221025.simg" /task/input/scene2_resample/statmap_z_2mm.nii.gz /task/input/scene2_resample/roi_mask_1mm_smooth.nii.gz
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--launcher", type=Path)
    parser.add_argument("--runner", type=Path)
    args = parser.parse_args()
    if bool(args.launcher) != bool(args.runner):
        parser.error("--launcher and --runner must be supplied together")
    launcher, runner = LAUNCH_STUB, RUN_STUB
    mode = "controlled stub"
    if args.launcher:
        launcher, runner = args.launcher.read_bytes(), args.runner.read_bytes()
        if hashlib.sha256(launcher).hexdigest() != LAUNCH_HASH or hashlib.sha256(runner).hexdigest() != RUN_HASH:
            raise ValueError("provided scripts differ from the inspected integration image")
        mode = "hash-matched integration scripts"
    with tempfile.TemporaryDirectory(prefix="scene2-relative-") as temp:
        root = Path(temp)
        source, episode, stage = root / "source", root / "episode", root / "stage"
        bundle = source / "software/computer_use_benchmark_bundle"
        staged_input = stage / "assets/input"
        staged_scene = stage / "assets/software/computer_use_benchmark_bundle/task/input/scene2_resample"
        staged_input.mkdir(parents=True)
        staged_scene.mkdir(parents=True)
        (staged_input / "data").write_bytes(b"fake")
        (bundle / "containers").mkdir(parents=True)
        for name in ("statmap_z_2mm.nii.gz", "roi_mask_1mm.nii.gz", "roi_mask_1mm_smooth.nii.gz"):
            (staged_scene / name).write_bytes(b"fake")
        (bundle / "containers" / IMAGE).write_bytes(b"fake")
        (source / "software/launch_gui.sh").write_bytes(launcher)
        (bundle / "run_scene.sh").write_bytes(runner)
        for name in ("README.txt", "containers_manifest.yaml"):
            (source / "software" / name).write_text("fake")
        (bundle / "containers_manifest.yaml").write_text("fake")
        script = SETUP.read_text().replace(
            "/media/user/data/agenthle/psychology_neuro/scene2_resample/base", str(source)
        ).replace("/home/user/scene2_resample/base", str(episode))
        user, group = pwd.getpwuid(os.getuid()).pw_name, grp.getgrgid(os.getgid()).gr_name
        script = script.replace("-o user -g user", f"-o {user} -g {group}")
        script = script.replace("user:user", f"{user}:{group}")
        subprocess.run(["bash", "-euo", "pipefail", "-c", script], check=True,
                       env=dict(os.environ, ALE_STAGE_DIR=str(stage)))
        shutil.rmtree(source)
        env = dict(os.environ, APPTAINER_RUNTIME="test-runtime")
        result = subprocess.run([str(episode / "software/launch_gui.sh"), "--dry-run"],
                                capture_output=True, text=True, check=True, env=env)
        staged = episode / "software/computer_use_benchmark_bundle"
        assert str(staged / "containers" / IMAGE) in result.stdout
        assert str(staged / "task") + ":/task" in result.stdout
        assert "/task/input/scene2_resample/statmap_z_2mm.nii.gz" in result.stdout
        assert "/task/input/scene2_resample/roi_mask_1mm_smooth.nii.gz" in result.stdout
    print(f"{mode}: dry run selects episode bundle after source removal")


if __name__ == "__main__":
    main()
