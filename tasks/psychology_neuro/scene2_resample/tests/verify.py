"""Score the three outputs with v1.1's verify_outputs.py, then gate the screenshot with a Judge.

verify_outputs.py gives v1.1's score: 0.7 when the mask lies on the statmap grid and the
statmap's mean, max and voxel count inside it match the reference, 0.3 when the CSV reports
them. It reads its own statmap copy in assets/, not the solver's input/. A score above 0 then
needs the screenshot to pass png_gate.py: the Judge reports what the image shows, and the rule
there requires a Slicer resampling panel with input roi_mask_1mm, reference statmap_z_2mm and
nearest-neighbor interpolation. Otherwise the reward is 0, as it is for a screenshot that is not
a PNG; a PNG larger than the Judge accepts is scaled down first. The outputs are scored from
private copies.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from orbit_verify import write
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
            capture_output=True, text=True, timeout=300)
        try:
            scored = json.loads(proc.stdout)
            score = float(scored["score"])
        except Exception:
            return {"reward": 0.0, "error": (proc.stderr or proc.stdout)[-2000:]}
        if score <= 0:
            return {"reward": 0.0, "scorer": scored}
        image = judge_image(local / "resample_settings.png")
        if image is None:
            return {"reward": 0.0, "scorer": scored, "screenshot_passed": False,
                    "screenshot": "resample_settings.png is not a PNG image"}
        passed, verdict = check(str(image))
        return {"reward": score if passed else 0.0, "scorer": scored,
                "screenshot_passed": passed, "screenshot": verdict}


write(verify())
