"""Step 3: RTDOSE from the sequenced dose, RTPLAN with the Engel segments, and the QA files.
usage: export.py <output dir> <work dir>"""
import json
import sys
from pathlib import Path

import numpy as np
import scipy.io as sio

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402

out, work = Path(sys.argv[1]), Path(sys.argv[2])
e = sio.loadmat(str(work / "export.mat"), squeeze_me=True, struct_as_record=False)
ctx = lib.load_ct()
ct, hu, origin, ps, zs = ctx
dose_zyx = np.transpose(np.asarray(e["dose"], float), (2, 0, 1))
assert dose_zyx.shape == hu.shape, dose_zyx.shape
lib.write_rtdose(out / "RTDOSE.dcm", dose_zyx, ctx)
shapes = [{"w": s.w, "L": s.L, "R": s.R, "leafPairPos": s.leafPairPos} for s in np.atleast_1d(e["shapes"])]
iso = [float(v) for v in np.atleast_1d(e["iso"])]
rs = lib.pydicom.dcmread(str(out / "RTSTRUCT_corrected.dcm"))
lib.write_rtplan(out / "RTPLAN.dcm", ctx, shapes, iso, rs.SOPInstanceUID)
meterset = [float(np.sum(s["w"])) for s in shapes]
metrics, _ = lib.dvh_metrics(out, ctx)
lib.write_qa(out, metrics, meterset, [len(np.atleast_1d(s["w"])) for s in shapes], dose_zyx, ctx, decisions=(
    "# Decisions\n\n"
    "- Rectum: RTROIInterpretedType was empty; set to ORGAN.\n"
    "- PTV_placeholder was the CTV (renamed CTV_Prostate, type CTV). PTV_7800 = CTV + 7 mm, 5 mm posterior (+y), "
    "a 3D expansion on the 3 mm CT grid, written as one CLOSED_PLANAR contour per region and slice.\n"
    "- External_partial lacked its superior slices; External re-derived from the CT: HU > -350, largest 3D component, "
    "1-voxel closing, one contour per slice, type EXTERNAL.\n"
    "- Previously tuned objectives: PTV squared deviation 2500 @ 77.5 Gy, underdose 10000 @ 76.5 Gy, overdose 30000 @ 78.2 Gy; "
    "rectum overdose 300 @ 45 / 600 @ 64 Gy; bladder 150 @ 45 / 350 @ 64 Gy; femoral heads 200 @ 38 Gy; penile bulb mean 25 @ 25 Gy; "
    "External 150 @ 45 / 150000 @ 74 Gy. The External hot-spot penalty was raised from 8000 to 150000 to keep Dmax under 83 Gy "
    "after sequencing in prior tuning. This reproduction uses those settings in one pass; "
    f"the resulting peak is {dose_zyx.max():.2f} Gy; see the DVH outcomes in report.md.\n"
    "- BeamMeterset = per-fraction sum of the beam's Engel segment weights (matRad weight units; no MU calibration is supplied).\n"))
print(json.dumps(metrics))
print("meterset", meterset)
