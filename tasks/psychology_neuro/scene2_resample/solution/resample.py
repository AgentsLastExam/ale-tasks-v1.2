"""Nearest-neighbor resample of roi_mask_1mm onto the statmap grid, and the ROI statistics."""

import csv
import sys
from pathlib import Path

import nibabel as nib
import numpy as np

inp, out = Path(sys.argv[1]), Path(sys.argv[2])
mask_img = nib.load(inp / "roi_mask_1mm.nii.gz")
stat_img = nib.load(inp / "statmap_z_2mm.nii.gz")
mask = np.asanyarray(mask_img.dataobj)
stat = np.asanyarray(stat_img.dataobj).astype(np.float64)

# statmap voxel index -> world -> mask voxel index, rounded to the nearest centre.
ijk = np.indices(stat.shape).reshape(3, -1)
to_mask = np.linalg.inv(mask_img.affine) @ stat_img.affine
src = np.rint(to_mask[:3, :3] @ ijk + to_mask[:3, 3:]).astype(int)
inside = np.all((src >= 0) & (src < np.array(mask.shape)[:, None]), axis=0)
resampled = np.zeros(ijk.shape[1], dtype=np.uint8)
resampled[inside] = mask[tuple(src[:, inside])] > 0.5
resampled = resampled.reshape(stat.shape)
nib.save(nib.Nifti1Image(resampled, stat_img.affine), out / "roi_mask_2mm_nn.nii.gz")

values = stat[resampled > 0]
with (out / "scene2_stats.csv").open("w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["roi", "mean", "max", "voxel_count"])
    writer.writerow(["roi_mask_2mm_nn", repr(float(values.mean())), repr(float(values.max())), int(values.size)])
