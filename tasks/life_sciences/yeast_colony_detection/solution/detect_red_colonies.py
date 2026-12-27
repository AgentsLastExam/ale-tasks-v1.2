"""Reference solution: find the red colonies in 6-1.jpg with the agent's Python and scikit-image.

1. Background: the agar's colour varies across the plate, so each channel's local background is a
   median over 45 px (computed on a 4x reduced image and scaled back).
2. Colonies: every compact object whose CIELAB colour differs from that background by more than
   6 units (smoothed), split into touching colonies by a watershed on the distance transform.
3. Colour: inside each colony (its inner disk, bright highlight removed) the red and green
   channels relative to the background; a colony is red when red exceeds green by 17% or more of
   the background (pale pink, cream and white colonies stay below) and it has 60 px or more.
4. Centre: the centre of the colony's largest inscribed disk, which a white neighbour or the
   plate rim merged into the segment does not pull away; kept when it lies inside the mask.
usage: detect_red_colonies.py <image> <mask> <output dir>
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from skimage import color, feature, measure, segmentation, transform

image_path, mask_path, out = sys.argv[1:4]
rgb = np.asarray(Image.open(image_path).convert("RGB")).astype(float)
mask = np.asarray(Image.open(mask_path).convert("L")) > 0
h, w = mask.shape


def background(channel):
    small = transform.resize(channel, (h // 4, w // 4), anti_aliasing=True)
    return transform.resize(ndi.median_filter(small, size=12), (h, w))


bg_rgb = np.stack([background(rgb[..., c]) for c in range(3)], -1)
lab, bg_lab = color.rgb2lab(rgb / 255), color.rgb2lab(np.clip(bg_rgb, 0, 255) / 255)
delta = ndi.gaussian_filter(np.sqrt(((lab - bg_lab) ** 2).sum(-1)), 0.8)
fg = (delta > 6) & ndi.binary_dilation(mask, iterations=25)
labels0, _ = ndi.label(fg)
dist = ndi.distance_transform_edt(fg)
peaks = feature.peak_local_max(ndi.gaussian_filter(dist, 1), min_distance=4, labels=labels0, exclude_border=False)
markers = np.zeros(fg.shape, int)
markers[tuple(peaks.T)] = np.arange(1, len(peaks) + 1)
labels = segmentation.watershed(-dist, markers, mask=fg)

ratio = rgb / np.maximum(bg_rgb, 1)
rows = []
for region in measure.regionprops(labels):
    if region.area < 60:
        continue
    r0, c0, r1, c1 = region.bbox
    sub = region.image
    dt = ndi.distance_transform_edt(np.pad(sub, 1))[1:-1, 1:-1]
    cy, cx = np.unravel_index(np.argmax(dt), dt.shape)
    radius = dt[cy, cx]
    yy, xx = np.mgrid[:sub.shape[0], :sub.shape[1]]
    disk = sub & (np.hypot(yy - cy, xx - cx) <= radius + 1.5)
    y, x = ndi.center_of_mass(disk)
    y, x = y + r0, x + c0
    inner = sub & (np.hypot(yy - cy, xx - cx) <= max(2.0, 0.65 * radius))
    pix = ratio[r0:r1, c0:c1][inner]
    lum = rgb[r0:r1, c0:c1][inner].mean(1)
    pix = pix[lum <= np.percentile(lum, 85)]
    redness = float(pix[:, 0].mean() - pix[:, 1].mean())
    if redness >= 0.17 and mask[int(round(y)), int(round(x))]:
        rows.append((x, y, int(region.area), redness))

rows.sort(key=lambda r: (r[1], r[0]))
out = Path(out)
(out / "measurements").mkdir(parents=True, exist_ok=True)
with open(out / "measurements" / "RedColonies.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["ObjectNumber", "Location_Center_X", "Location_Center_Y", "AreaShape_Area", "Redness"])
    for number, (x, y, area, redness) in enumerate(rows, 1):
        writer.writerow([number, f"{x:.2f}", f"{y:.2f}", area, f"{redness:.3f}"])
(out / "answer.json").write_text(json.dumps({"colony_count": len(rows)}) + "\n")
print(f"{len(rows)} red colonies")
