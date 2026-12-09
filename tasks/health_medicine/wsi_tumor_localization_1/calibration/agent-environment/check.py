"""As the agent, offline: the instruction's software runs (versions, the helper on slide.tif, the
OpenSlide and libtiff command-line tools, the image libraries), input/ is read-only, gains no
__pycache__ and has one modification time, the thread limits are set, there is no network and no
sudo, and the agent's home holds only its own files besides the framework's .cua-driver. Writes
the reference point only if all of that holds."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path("/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point")
SLIDE = BASE / "input" / "slide.tif"
failures = []


def check(name, condition, detail=""):
    print(f"{'ok  ' if condition else 'FAIL'} {name} {detail}")
    if not condition:
        failures.append(name)


import cv2  # noqa: E402
import matplotlib  # noqa: E402
import numpy as np  # noqa: E402
import openslide  # noqa: E402
import PIL  # noqa: E402
import scipy  # noqa: E402
import shapely  # noqa: E402
import skimage  # noqa: E402
import sklearn  # noqa: E402
import tifffile  # noqa: E402

versions = {"python": sys.version.split()[0], "openslide-python": openslide.__version__,
            "OpenSlide": openslide.__library_version__, "numpy": np.__version__, "scipy": scipy.__version__,
            "PIL": PIL.__version__, "shapely": shapely.__version__, "skimage": skimage.__version__,
            "sklearn": sklearn.__version__, "tifffile": tifffile.__version__, "cv2": cv2.__version__,
            "matplotlib": matplotlib.__version__}
print(versions)
check("python is /opt/python 3.12", sys.version_info[:2] == (3, 12) and sys.base_prefix == "/opt/python", sys.base_prefix)
check("OpenSlide 4.0.1 under openslide-python 1.4.7", versions["OpenSlide"] == "4.0.1" and versions["openslide-python"] == "1.4.7")
check("Pillow 12.x (v1.1's manifest: >=10,<13)", PIL.__version__.split(".")[0] == "12", PIL.__version__)
for program in ("python", "python3", "pip", "openslide-show-properties", "openslide-write-png", "tiffinfo"):
    check(f"{program} on PATH", shutil.which(program) is not None, shutil.which(program) or "")
check("python3 is the same Python", os.path.realpath(shutil.which("python3")) == os.path.realpath(sys.executable))

sys.path.insert(0, str(BASE / "input"))
from wsi_tools import WSINavigationEnvironment  # noqa: E402

env = WSINavigationEnvironment(str(SLIDE))
meta = env.get_slide_metadata()
check("helper reads the slide", meta["dimensions_level0"] == (97792, 221184) and meta["level_count"] == 10, str(meta["dimensions_level0"]))
check("helper thumbnail", max(env.get_thumbnail(2048).size) == 2048)
check("helper level-0 region", env.read_region(40000, 100000, 256, 256).size == (256, 256))
env.close()
check("input/ unchanged", sorted(p.name for p in (BASE / "input").iterdir()) == ["slide.tif", "wsi_tools.py"])
inputs = [BASE / "input", *(BASE / "input").iterdir()]
mtimes = {p.lstat().st_mtime for p in inputs}
check("inputs share one mtime (2026-10-27 00:00 UTC)", mtimes == {1793059200}, str(mtimes))
try:
    (BASE / "input" / "probe").write_text("x")
    check("input/ is read-only", False)
except PermissionError:
    check("input/ is read-only", True)

with tempfile.TemporaryDirectory() as tmp:
    props = subprocess.run(["openslide-show-properties", str(SLIDE)], capture_output=True, text=True)
    check("openslide-show-properties", props.returncode == 0 and "openslide.mpp-x" in props.stdout)
    png = Path(tmp) / "r.png"
    subprocess.run(["openslide-write-png", str(SLIDE), "40000", "100000", "1", "300", "200", str(png)])
    image = cv2.imread(str(png))
    check("openslide-write-png", image is not None and image.shape == (200, 300, 3))
    info = subprocess.run(["tiffinfo", "-0", str(SLIDE)], capture_output=True, text=True)
    check("tiffinfo", "Image Width: 97792" in info.stdout)

for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "TIFFFILE_NUM_THREADS", "TIFFFILE_NUM_IOTHREADS"):
    check(f"{name}=4", os.environ.get(name) == "4", os.environ.get(name, "unset"))
check("PYTHONDONTWRITEBYTECODE", os.environ.get("PYTHONDONTWRITEBYTECODE") == "1")
check("OpenCV uses 4 threads", cv2.getNumThreads() == 4, str(cv2.getNumThreads()))

try:
    socket.create_connection(("1.1.1.1", 443), timeout=5).close()
    check("no network", False)
except OSError as exc:
    check("no network", True, type(exc).__name__)
sudo = subprocess.run(["sudo", "-n", "true"], capture_output=True) if shutil.which("sudo") else None
check("no sudo", sudo is None or sudo.returncode != 0)
# .cua-driver is the framework's: its Cua Driver creates it, owned by root, when the sandbox starts;
# it is in no image.
foreign = subprocess.run(["find", "/home/user", "-path", "/home/user/.cua-driver", "-prune", "-o", "!", "-user", "user",
                          "-print"], capture_output=True, text=True).stdout.strip()
check("home holds only the agent's files", foreign == "", foreign[:300])

if failures:
    sys.exit(f"{len(failures)} check(s) failed: {failures}; no prediction written")
(BASE / "output" / "prediction.json").write_text(json.dumps({"x": 71609.22907, "y": 126550.81485}) + "\n")
print("all checks passed; reference point written")
