"""A deliberately naive red-colony detector: one threshold on red minus green, no colour model.

Smooth R - G (0-255 units) with a Gaussian of sigma 1 px, keep pixels above the threshold, take
8-connected components of at least 15 px (no splitting of touching colonies), and report each
component whose centroid falls inside the plate-region mask.
usage: python naive_threshold.py <6-1.jpg> <PlateTemplate.png> <output dir> <threshold>
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage import measure

image, mask_path, out, threshold = sys.argv[1], sys.argv[2], Path(sys.argv[3]), float(sys.argv[4])
rgb = np.asarray(Image.open(image).convert("RGB")).astype(float)
mask = np.asarray(Image.open(mask_path).convert("L")) > 127
redness = ndi.gaussian_filter(rgb[..., 0] - rgb[..., 1], 1.0)
labels = measure.label(redness > threshold, connectivity=2)
rows = []
for region in measure.regionprops(labels):
    y, x = region.centroid
    if region.area >= 15 and mask[int(round(y)), int(round(x))]:
        rows.append((x, y))
(out / "measurements").mkdir(parents=True, exist_ok=True)
with open(out / "measurements" / "RedColonies.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["ObjectNumber", "Location_Center_X", "Location_Center_Y"])
    for number, (x, y) in enumerate(rows, 1):
        writer.writerow([number, f"{x:.3f}", f"{y:.3f}"])
(out / "answer.json").write_text(json.dumps({"colony_count": len(rows)}) + "\n")
print(f"threshold {threshold:g}: {len(rows)} colonies")
