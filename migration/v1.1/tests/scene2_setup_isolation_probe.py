"""Exercise the scene2 setup with tiny files, including a legacy hard link."""

import grp
import os
import pwd
import subprocess
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[3]
SETUP = REPO / "tasks/psychology_neuro/scene2_resample/setup/run.sh"
IMAGE = "slicer_5.0.3_20221025.simg"


def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        test_root = Path(temp)
        source = test_root / "source"
        episode = test_root / "episode"
        stage = test_root / "stage"
        bundle = source / "software/computer_use_benchmark_bundle"
        staged_input = stage / "assets/input"
        staged_scene = stage / "assets/software/computer_use_benchmark_bundle/task/input/scene2_resample"
        staged_input.mkdir(parents=True)
        staged_scene.mkdir(parents=True)
        (staged_input / "input.nii").write_bytes(b"staged input")
        (staged_scene / "input.nii").write_bytes(b"staged scene input")
        (bundle / "containers").mkdir(parents=True)
        image = bundle / "containers" / IMAGE
        image.write_bytes(b"original image")
        for name in ("launch_gui.sh", "README.txt", "containers_manifest.yaml"):
            (source / "software" / name).write_text(name)
        for name in ("run_scene.sh", "containers_manifest.yaml"):
            (bundle / name).write_text(name)

        # Model a rerun over a setup created by the former hard-link approach.
        episode_image = episode / "software/computer_use_benchmark_bundle/containers" / IMAGE
        episode_image.parent.mkdir(parents=True)
        os.link(image, episode_image)
        source_stat = image.stat()

        # Use the current identity; production setup uses the guest's user account.
        script = SETUP.read_text().replace(
            "/media/user/data/agenthle/psychology_neuro/scene2_resample/base", str(source)
        ).replace("/home/user/scene2_resample/base", str(episode))
        user = pwd.getpwuid(os.getuid()).pw_name
        group = grp.getgrgid(os.getgid()).gr_name
        script = script.replace("-o user -g user", f"-o {user} -g {group}")
        script = script.replace("user:user", f"{user}:{group}")
        env = dict(os.environ, ALE_STAGE_DIR=str(stage))
        subprocess.run(["bash", "-euo", "pipefail", "-c", script], check=True, env=env)
        assert (episode / "input/input.nii").read_bytes() == b"staged input"
        scene_input = episode / "software/computer_use_benchmark_bundle/task/input/scene2_resample/input.nii"
        assert scene_input.read_bytes() == b"staged scene input"
        assert image.stat().st_ino != episode_image.stat().st_ino
        assert image.stat().st_mode == source_stat.st_mode
        assert (image.stat().st_uid, image.stat().st_gid) == (source_stat.st_uid, source_stat.st_gid)
        assert episode_image.read_bytes() == b"original image"
        episode_image.write_bytes(b"episode modified")
        assert image.read_bytes() == b"original image"
    print("scene2 setup preserves the shared source on a legacy hard-link rerun")


if __name__ == "__main__":
    main()
