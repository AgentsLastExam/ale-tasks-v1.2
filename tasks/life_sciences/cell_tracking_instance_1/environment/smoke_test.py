"""Build check for the cell tracking image, run as the agent with a scratch HOME (usage: smoke_test.py <task dir>)."""

import os
import shutil
import socket
import sys
import tempfile

import cellpose
import cv2
import imagecodecs
import matplotlib
import numpy as np
import PIL
import scipy
import skimage
import tifffile
import torch
from cellpose import models
from importlib.metadata import version
from PIL import Image
from scipy import ndimage as ndi
from skimage.feature import peak_local_max
from skimage.segmentation import watershed

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

base = sys.argv[1]
expected = {"numpy": (np, "2.2.6"), "pillow": (PIL, "11.0.0"), "tifffile": (tifffile, "2024.8.30"),
            "imagecodecs": (imagecodecs, "2026.11.11"), "scipy": (scipy, "1.15.3"),
            "scikit-image": (skimage, "0.25.2"), "matplotlib": (matplotlib, "3.11.2"),
            "torch": (torch, "2.11.0+cpu"), "opencv-python-headless": (cv2, "5.1.0")}
assert sys.version_info[:2] == (3, 12), sys.version
for name, (module, want) in expected.items():
    assert module.__version__.startswith(want), (name, module.__version__)
assert version("cellpose") == "3.1.1.3", version("cellpose")
assert torch.get_num_threads() == 4, torch.get_num_threads()
for tool in ("python", "python3", "pip", "cellpose", "tifffile", "identify"):
    assert shutil.which(tool), tool

frame = os.path.join(base, "input", "01", "t000.tif")
a = tifffile.imread(frame)
b = np.array(Image.open(frame))
assert a.shape == (1024, 1024) and a.dtype == np.uint8 and np.array_equal(a, b)

smooth = ndi.gaussian_filter(a.astype(float), 3)
peaks = peak_local_max(ndi.gaussian_filter(smooth, 4), min_distance=17, threshold_abs=28)
seeds = np.zeros(a.shape, np.int32)
seeds[tuple(peaks.T)] = np.arange(1, len(peaks) + 1)
labels = watershed(-smooth, seeds, mask=smooth > 8)
assert 20 <= labels.max() <= 60, labels.max()

for model_type in ("cyto2", "nuclei", "cyto3"):
    model = models.Cellpose(gpu=False, model_type=model_type)
masks = model.eval(a, diameter=90, channels=[0, 0])[0]
assert 25 <= masks.max() <= 50, masks.max()

with tempfile.TemporaryDirectory() as tmp:
    tifffile.imwrite(os.path.join(tmp, "mask000.tif"), masks.astype(np.uint16), compression="zlib")
    assert np.array_equal(tifffile.imread(os.path.join(tmp, "mask000.tif")), masks)
    cv2.imwrite(os.path.join(tmp, "view.png"), cv2.normalize(a, None, 0, 255, cv2.NORM_MINMAX))
    plt.imshow(masks)
    plt.savefig(os.path.join(tmp, "view2.png"))

try:
    socket.create_connection(("pypi.org", 443), timeout=5)
    print("note: network reachable during build")
except OSError:
    pass
print("smoke ok:", cellpose.__file__, masks.max(), "cells")
