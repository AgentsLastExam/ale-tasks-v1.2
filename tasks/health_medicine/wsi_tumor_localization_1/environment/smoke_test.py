"""Build check, run as the agent user: the stack imports at the pinned versions, everything in the
task directory has the one staged modification time, the staged helper opens slide.tif and reads
it at several levels without writing into input/, tifffile reads its pyramid, the OpenSlide and
libtiff command-line tools run, and the image libraries work on a patch.

usage: python smoke_test.py <task base directory>
"""

import ctypes.util
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import matplotlib
import numpy as np
import openslide
import PIL
import scipy
import shapely
import skimage
import sklearn
import tifffile
from matplotlib import pyplot as plt
from scipy import ndimage
from shapely.geometry import Polygon
from skimage.color import rgb2hed
from sklearn.cluster import KMeans

base = Path(sys.argv[1])
slide_path = base / "input" / "slide.tif"
versions = {
    "openslide-python": openslide.__version__, "OpenSlide": openslide.__library_version__,
    "numpy": np.__version__, "scipy": scipy.__version__, "PIL": PIL.__version__,
    "shapely": shapely.__version__, "skimage": skimage.__version__, "sklearn": sklearn.__version__,
    "tifffile": tifffile.__version__, "cv2": cv2.__version__, "matplotlib": matplotlib.__version__,
}
expected = {
    "openslide-python": "1.4.7", "OpenSlide": "4.0.1", "numpy": "2.5.4", "scipy": "1.18.1",
    "PIL": "12.3.0", "shapely": "2.2.0", "skimage": "0.26.0", "sklearn": "1.9.1",
    "tifffile": "2026.11.16", "cv2": "5.1.0", "matplotlib": "3.11.2",
}
assert versions == expected, versions

# One modification time for the task directory and everything in it (the Dockerfile's touch).
STAMP = 1793059200  # 2026-10-27 00:00 UTC
stamps = {str(p): p.lstat().st_mtime for p in [base, *base.rglob("*")]}
assert set(stamps.values()) == {STAMP}, {k: v for k, v in stamps.items() if v != STAMP}
assert len(stamps) == 5, sorted(stamps)  # center_point, input, slide.tif, wsi_tools.py, output

# The helper, imported from input/ as the instruction suggests; input/ stays unchanged.
before = sorted(p.name for p in (base / "input").iterdir())
assert before == ["slide.tif", "wsi_tools.py"], before
sys.path.insert(0, str(base / "input"))
from wsi_tools import WSINavigationEnvironment  # noqa: E402

env = WSINavigationEnvironment(str(slide_path))
meta = env.get_slide_metadata()
assert meta["dimensions_level0"] == (97792, 221184) and meta["level_count"] == 10, meta
assert meta["mpp"] == "0.24309399999999998", meta["mpp"]
thumb = env.get_thumbnail(1024)
assert max(thumb.size) == 1024, thumb.size
mask = env.get_tissue_mask()
assert mask.shape == (432, 191) and 0.01 < mask.mean() < 0.9, (mask.shape, mask.mean())
patch = env.read_region(48896 - 512, 110592 - 512, 1024, 1024, level=2)
assert patch.size == (1024, 1024) and patch.mode == "RGBA", (patch.size, patch.mode)
level0 = np.asarray(env.read_region(40000, 100000, 512, 512, level=0).convert("RGB"))
assert level0.shape == (512, 512, 3)
assert env.slide.properties["openslide.vendor"] == "philips"
env.close()
assert sorted(p.name for p in (base / "input").iterdir()) == before, "importing wsi_tools wrote into input/"

# The system library (Ubuntu's OpenSlide 3.4.1) is what ctypes finds, as v1.1 runs did.
assert ctypes.util.find_library("openslide") == "libopenslide.so.0", ctypes.util.find_library("openslide")

with tifffile.TiffFile(slide_path) as tif:
    assert tif.pages[0].shape == (221184, 97792, 3), tif.pages[0].shape
    assert len(tif.series[0].levels) == 10, len(tif.series[0].levels)

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    props = subprocess.run(["openslide-show-properties", str(slide_path)], capture_output=True, text=True, check=True)
    assert "openslide.vendor: 'philips'" in props.stdout, props.stdout[:500]
    png = tmp / "region.png"
    subprocess.run(["openslide-write-png", str(slide_path), "40000", "100000", "2", "512", "512", str(png)], check=True)
    region = cv2.imread(str(png))
    assert region is not None and region.shape == (512, 512, 3), None if region is None else region.shape
    info = subprocess.run(["tiffinfo", "-0", str(slide_path)], capture_output=True, text=True)
    assert "Image Width: 97792" in info.stdout, info.stdout[:500] + info.stderr[:500]

    hed = rgb2hed(level0)
    labels = ndimage.label(hed[..., 0] > np.median(hed[..., 0]))[1]
    km = KMeans(n_clusters=2, n_init=1, random_state=0).fit(level0.reshape(-1, 3)[::64].astype(float))
    assert labels > 0 and len(km.cluster_centers_) == 2
    assert abs(Polygon([(0, 0), (10, 0), (10, 10), (0, 10)]).buffer(1).area - 143.1) < 0.2
    matplotlib.use("Agg")
    plt.imshow(np.asarray(thumb))
    plt.savefig(tmp / "thumb.png")
    assert (tmp / "thumb.png").stat().st_size > 1000

print(f"smoke test passed: {versions}")
