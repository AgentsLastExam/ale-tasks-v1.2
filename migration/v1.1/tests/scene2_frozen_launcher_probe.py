"""Test the frozen generator's absolute launcher with a tiny synthetic bundle."""

import grp
import os
import pwd
import subprocess
import tempfile
from pathlib import Path

SETUP = Path(__file__).resolve().parents[3] / "tasks/psychology_neuro/scene2_resample/setup/run.sh"
IMAGE = "slicer_5.0.3_20221025.simg"


def main():
    with tempfile.TemporaryDirectory(prefix="scene2-frozen-") as temp:
        root = Path(temp)
        source, episode, raw = root / "source", root / "episode", root / "historical-raw-bundle"
        stage = root / "stage"
        bundle = source / "software/computer_use_benchmark_bundle"
        staged_input = stage / "assets/input"
        staged_scene = stage / "assets/software/computer_use_benchmark_bundle/task/input/scene2_resample"
        staged_input.mkdir(parents=True)
        staged_scene.mkdir(parents=True)
        (staged_input / "data").write_text("data")
        (bundle / "containers").mkdir(parents=True)
        (bundle / "containers" / IMAGE).write_bytes(b"synthetic image")
        (source / "software/launch_gui.sh").write_text(
            '#!/usr/bin/env bash\nset -euo pipefail\n'
            f'exec "{raw}/run_scene.sh" "scene2_resample" "$@"\n'
        )
        for name in ("README.txt", "containers_manifest.yaml"):
            (source / "software" / name).write_text("test")
        (bundle / "containers_manifest.yaml").write_text("test")
        (bundle / "run_scene.sh").write_text('#!/usr/bin/env bash\necho "episode bundle invoked"\n')
        script = SETUP.read_text().replace(
            "/media/user/data/agenthle/psychology_neuro/scene2_resample/base", str(source)
        ).replace("/home/user/scene2_resample/base", str(episode))
        user, group = pwd.getpwuid(os.getuid()).pw_name, grp.getgrgid(os.getgid()).gr_name
        script = script.replace("-o user -g user", f"-o {user} -g {group}")
        script = script.replace("user:user", f"{user}:{group}")
        subprocess.run(["bash", "-euo", "pipefail", "-c", script], check=True,
                       env=dict(os.environ, ALE_STAGE_DIR=str(stage)))
        image = episode / "software/computer_use_benchmark_bundle/containers" / IMAGE
        assert image.is_file()
        launch = episode / "software/launch_gui.sh"
        result = subprocess.run([str(launch), "--dry-run"], capture_output=True, text=True)
        assert result.returncode == 127 and "No such file or directory" in result.stderr
        raw.mkdir()
        runner = raw / "run_scene.sh"
        runner.write_text('#!/usr/bin/env bash\necho "historical raw bundle invoked"\n')
        runner.chmod(0o755)
        result = subprocess.run([str(launch), "--dry-run"], capture_output=True, text=True, check=True)
        assert result.stdout.strip() == "historical raw bundle invoked"
    print("frozen-generator launcher needs the historical bundle despite the copied image")


if __name__ == "__main__":
    main()
