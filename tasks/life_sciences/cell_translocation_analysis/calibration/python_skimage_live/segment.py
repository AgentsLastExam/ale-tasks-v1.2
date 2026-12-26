"""A scikit-image analysis written for this case (adapted from the audit's pipeline.py).

Nuclei from w2 (DNA): Gaussian smoothing, 3-class Otsu (lower threshold), hole filling, watershed
declumping on smoothed intensity peaks, 10-40 px equivalent diameter, border objects removed. Cells:
nuclei expanded by `expand` px; cytoplasm: cell minus the nucleus eroded by one pixel. GFP (w1)
means are kept in raw 16-bit counts, which the scorer must accept (it compares by correlation).

usage: python segment.py <images dir> <output dir> [expand px]
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import tifffile
from scipy import ndimage as ndi
from skimage import feature, filters, measure, segmentation

images, out = Path(sys.argv[1]), Path(sys.argv[2])
expand = int(sys.argv[3]) if len(sys.argv) > 3 else 10
wells = list(csv.DictReader(open(images / "Translocation_doses_and_controls.csv", newline="")))


def nuclei(dna):
    smooth = filters.gaussian(dna, sigma=1.3488 / 2.35 * 2, preserve_range=True)
    mask = ndi.binary_fill_holes(smooth > filters.threshold_multiotsu(smooth, classes=3)[0])
    first = measure.label(mask)
    peaks_img = filters.gaussian(dna, sigma=6.7 / 2.35, preserve_range=True)
    coords = feature.peak_local_max(peaks_img, min_distance=5, labels=first, exclude_border=False)
    markers = np.zeros_like(first)
    markers[tuple(coords.T)] = np.arange(1, len(coords) + 1)
    lab = segmentation.watershed(-peaks_img, markers, mask=mask)
    keep = np.zeros(lab.max() + 1, bool)
    for p in measure.regionprops(lab):
        keep[p.label] = 10 <= p.equivalent_diameter_area <= 40
    lab = segmentation.clear_border(np.where(keep[lab], lab, 0))
    return segmentation.relabel_sequential(lab)[0]


def stats(lab, n, dna, gfp):
    idx = np.arange(1, n + 1)
    cy, cx = np.array(ndi.center_of_mass(np.ones_like(gfp), lab, idx)).T if n else ([], [])
    mean = ndi.mean(gfp, lab, idx)
    corr = []
    for k, sl in enumerate(ndi.find_objects(lab, n), 1):
        m = lab[sl] == k if sl is not None else None
        a, b = (dna[sl][m], gfp[sl][m]) if sl is not None else (np.array([]), np.array([]))
        corr.append(float(np.corrcoef(a, b)[0, 1]) if a.size > 2 and a.std() > 0 and b.std() > 0 else float("nan"))
    return cx, cy, mean, corr


rows = {"Nuclei.csv": [], "Cytoplasm.csv": [], "Cells.csv": []}
fractions = {}
for number, well in enumerate(wells, 1):
    w = well["Well"]
    gfp = tifffile.imread(images / f"BBBC013_{w}_s1_w1.tif").astype(float)
    dna = tifffile.imread(images / f"BBBC013_{w}_s1_w2.tif").astype(float)
    nuc = nuclei(dna / 65535)
    n = int(nuc.max())
    cells = segmentation.expand_labels(nuc, distance=expand)
    eroded = np.zeros_like(nuc)
    for p in measure.regionprops(nuc):
        eroded[p.slice][ndi.binary_erosion(nuc[p.slice] == p.label)] = p.label
    cyto = np.where(eroded > 0, 0, cells)
    nx, ny, nm, nc = stats(nuc, n, dna, gfp)
    cx, cy, cm, cc = stats(cyto, n, dna, gfp)
    lx, ly, _, _ = stats(cells, n, dna, gfp)
    pos = 0
    for k in range(n):
        ratio = nm[k] / cm[k] if np.isfinite(cm[k]) and cm[k] != 0 else float("nan")
        pos += np.isfinite(ratio) and ratio > 4.0
        rows["Nuclei.csv"].append([number, k + 1, nx[k], ny[k], nm[k], nc[k], ratio])
        rows["Cytoplasm.csv"].append([number, k + 1, cx[k], cy[k], cm[k], cc[k], ratio])
        rows["Cells.csv"].append([number, k + 1, lx[k], ly[k]])
    if float(well["PosNegCtrls"]) == 0.5 and float(well["Dose"]) > 0:
        fractions[float(well["Dose"])] = (int(pos), n)

out.mkdir(parents=True, exist_ok=True)
header = ["ImageNumber", "ObjectNumber", "Location_Center_X", "Location_Center_Y",
          "Intensity_MeanIntensity_GFP", "Correlation_Correlation_DNA_GFP", "Math_IntensityRatio"]
for name, data in rows.items():
    with open(out / name, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header if name != "Cells.csv" else header[:4])
        writer.writerows(data)
answer = {"minimum_dose": None, "positive_percentage": None}
for dose, (pos, n) in sorted(fractions.items()):
    print(f"dose {dose:g}: {pos}/{n}")
    if n and pos >= 0.8 * n:
        answer = {"minimum_dose": dose, "positive_percentage": round(pos / n, 4)}
        break
(out / "answer.json").write_text(json.dumps(answer) + "\n")
print(answer, sum(len(v) for v in rows.values()) // 3, "objects")
