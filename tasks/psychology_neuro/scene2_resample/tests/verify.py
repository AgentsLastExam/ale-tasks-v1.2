"""Gate the independent ROI (0.7) and CSV (0.3) scores on visible Slicer settings."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from png_gate import check  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/psychology_neuro/scene2_resample/base/output")
NAMES = ("roi_mask_2mm_nn.nii.gz", "resample_settings.png", "scene2_stats.csv")
ASSETS = HERE / "assets"
JUDGE_MAX_BYTES = 19 * 1024 * 1024  # the Judge takes images up to 20 MB


def judge_image(path: Path) -> Path | None:
    """The screenshot as the Judge receives it, or None when it is not a PNG."""
    with Image.open(path) as image:
        if image.format != "PNG":
            return None
        if path.stat().st_size <= JUDGE_MAX_BYTES:
            return path
        image = image.convert("RGB")
    smaller = path.with_name("resample_settings_scaled.png")
    while True:
        image = image.resize((max(1, image.width // 2), max(1, image.height // 2)))
        image.save(smaller, format="PNG", optimize=True)
        if smaller.stat().st_size <= JUDGE_MAX_BYTES:
            return smaller


def verify() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "output"
        local.mkdir()
        for name in NAMES:
            if (OUTPUT / name).is_file():
                shutil.copyfile(OUTPUT / name, local / name)
        proc = subprocess.run(
            [sys.executable, "-I", str(HERE / "verify_outputs.py"),
             "--task-name", "scene2_resample",
             "--statmap", str(ASSETS / "statmap_z_2mm.nii.gz"),
             "--reference-dir", str(ASSETS), "--output-dir", str(local)],
            stdout=subprocess.PIPE, text=True, timeout=300, check=True)
        scored = json.loads(proc.stdout)
        score = scored["score"]
        if type(score) not in (int, float) or score not in (0.0, 0.3, 0.7, 1.0):
            raise ValueError("Invalid score from verify_outputs.py")
        if score == 0:
            return {"reward": 0.0, "scorer": scored}
        image = judge_image(local / "resample_settings.png")
        if image is None:
            return {"reward": 0.0, "scorer": scored, "screenshot_passed": False,
                    "screenshot": "resample_settings.png is not a PNG image"}
        passed, verdict = check(str(image))
        return {"reward": score if passed else 0.0, "scorer": scored,
                "screenshot_passed": passed, "screenshot": verdict}


if __name__ == "__main__":
    from orbit_verify import write

    write(verify())
