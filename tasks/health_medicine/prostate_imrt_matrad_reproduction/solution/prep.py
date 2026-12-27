"""Step 1: repair the structures (repair_recipes.md), write RTSTRUCT_corrected.dcm and export the
CT and every structure's voxels for matRad. usage: prep.py <output dir> <work dir>"""
import json
import sys
from pathlib import Path

import numpy as np
import scipy.io as sio

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402

out, work = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
work.mkdir(parents=True, exist_ok=True)
rs, ctx = lib.repaired_rtstruct()
lib.pydicom.dcmwrite(str(out / "RTSTRUCT_corrected.dcm"), rs, enforce_file_format=True)
ct, hu, origin, ps, zs = ctx
masks = lib.roi_masks(lib.pydicom.dcmread(str(out / "RTSTRUCT_corrected.dcm")), hu.shape, origin, ps, zs)
rois = []
for name, m in masks.items():  # every structure of the RTSTRUCT, the External included
    if m.any():
        idx = np.flatnonzero(np.transpose(m, (1, 2, 0)).ravel(order="F")) + 1  # matRad (y, x, z), 1-based
        rois.append({"name": name, "indices": idx.astype(float).reshape(-1, 1)})
nz, ny, nx = hu.shape
sio.savemat(str(work / "matrad_import.mat"), {
    "cubeHU": np.transpose(hu, (1, 2, 0)), "x": (origin[0] + np.arange(nx) * ps[1])[None],
    "y": (origin[1] + np.arange(ny) * ps[0])[None], "z": np.array(zs)[None],
    "res": np.array([[ps[1], ps[0], zs[1] - zs[0]]]), "rois": np.array([[r] for r in rois], dtype=object)},
    do_compression=True)
print(json.dumps({"rois": [r["name"] for r in rois], "voxels": {r["name"]: int(r["indices"].size) for r in rois}}))
