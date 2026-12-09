"""Helpers for the reference solution (an agent's Python side): CT and RTSTRUCT I/O, the
structure repairs from repair_recipes.md, DICOM-RT writers and the independent QA files.
Runs under the environment's Python (python3 = /opt/rtplan-matrad)."""
from __future__ import annotations

import copy
import csv
import glob
import json
from pathlib import Path

import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid
from scipy import ndimage as ndi
from skimage import measure
from skimage.draw import polygon as skpoly

BASE = Path("/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base")
INPUT = BASE / "input"
ANGLES = [0, 51, 102, 153, 204, 255, 306]
NFX = 39


def load_ct():
    sl = [pydicom.dcmread(f) for f in glob.glob(str(INPUT / "dicom/CT/*.dcm"))]
    sl.sort(key=lambda s: float(s.ImagePositionPatient[2]))
    hu = np.stack([s.pixel_array.astype(np.float64) * float(s.RescaleSlope) + float(s.RescaleIntercept) for s in sl])
    origin = [float(v) for v in sl[0].ImagePositionPatient]
    ps = [float(v) for v in sl[0].PixelSpacing]  # (row = y, col = x)
    zs = [float(s.ImagePositionPatient[2]) for s in sl]
    return sl, hu, origin, ps, zs  # hu is (z, y, x)


def rasterize(contours, shape, origin, ps, zs):
    m = np.zeros(shape, bool)
    for c in contours:
        pts = np.asarray(c.ContourData, float).reshape(-1, 3)
        if len(pts) < 3:
            continue
        k = int(round((pts[0, 2] - zs[0]) / (zs[1] - zs[0])))
        if not 0 <= k < shape[0]:
            continue
        rr, cc = skpoly((pts[:, 1] - origin[1]) / ps[0], (pts[:, 0] - origin[0]) / ps[1], shape=shape[1:])
        s = np.zeros(shape[1:], bool)
        s[rr, cc] = True
        m[k] ^= s
    return m


def roi_masks(rs, shape, origin, ps, zs):
    names = {int(s.ROINumber): str(s.ROIName) for s in rs.StructureSetROISequence}
    return {names[int(rc.ReferencedROINumber)]: rasterize(getattr(rc, "ContourSequence", []), shape, origin, ps, zs)
            for rc in rs.ROIContourSequence}


def external_from_ct(hu):
    """repair_recipes.md: HU > -350, largest 3D component, closing with a 1-voxel radius."""
    body = hu > -350
    lab, n = ndi.label(body)
    body = lab == (1 + int(np.argmax(ndi.sum(body, lab, range(1, n + 1)))))
    body = ndi.binary_closing(np.pad(body, 1), structure=ndi.generate_binary_structure(3, 1))[1:-1, 1:-1, 1:-1] | body
    for k in range(body.shape[0]):
        body[k] = ndi.binary_fill_holes(body[k])
    return body


def expand_ptv(ctv, ps, dz, margin=7.0, posterior=5.0):
    """CTV + 7 mm, 5 mm towards posterior (+y for this head-first supine CT), 3D on the CT grid."""
    out = np.zeros_like(ctv)
    dyv, dxv = ps
    r = [int(margin // d) for d in (dz, dyv, dxv)]
    for oz in range(-r[0], r[0] + 1):
        for oy in range(-r[1], r[1] + 1):
            for ox in range(-r[2], r[2] + 1):
                z, y, x = oz * dz, oy * dyv, ox * dxv
                ok = ((x / margin) ** 2 + (z / margin) ** 2 + (y / posterior) ** 2 <= 1 + 1e-9) if y > 0 \
                    else (x * x + y * y + z * z <= margin * margin + 1e-9)
                if ok:
                    sh = np.zeros_like(ctv)
                    src = tuple(slice(max(0, -o), n - max(0, o)) for o, n in zip((oz, oy, ox), ctv.shape))
                    dst = tuple(slice(max(0, o), n - max(0, -o)) for o, n in zip((oz, oy, ox), ctv.shape))
                    sh[dst] = ctv[src]
                    out |= sh
    return out


def mask_to_contours(mask_zyx, origin, ps, zs, ct_slices, single=False):
    """One CLOSED_PLANAR polygon per connected region and slice, traced at the 0.5 level."""
    seq = Sequence()
    for k in range(mask_zyx.shape[0]):
        s = mask_zyx[k]
        if not s.any():
            continue
        cs = [c - 1 for c in measure.find_contours(np.pad(s.astype(float), 1), 0.5) if len(c) >= 4]
        if single and cs:
            cs = [max(cs, key=len)]
        for c in cs:
            rr, cc = skpoly(c[:, 0], c[:, 1], shape=s.shape)
            if rr.size and s[rr, cc].mean() < 0.5:  # a hole's outline
                continue
            pts = np.column_stack([origin[0] + c[:, 1] * ps[1], origin[1] + c[:, 0] * ps[0], np.full(len(c), zs[k])])[:-1]
            d, ci = Dataset(), Dataset()
            ci.ReferencedSOPClassUID = ct_slices[k].SOPClassUID
            ci.ReferencedSOPInstanceUID = ct_slices[k].SOPInstanceUID
            d.ContourImageSequence = Sequence([ci])
            d.ContourGeometricType = "CLOSED_PLANAR"
            d.NumberOfContourPoints = len(pts)
            d.ContourData = [round(float(v), 3) for v in pts.ravel()]
            seq.append(d)
    return seq


def _num(rs, name):
    return next(int(s.ROINumber) for s in rs.StructureSetROISequence if str(s.ROIName) == name)


def repaired_rtstruct():
    """The three repairs: Rectum typed ORGAN; PTV_placeholder (a CTV) renamed CTV_Prostate and
    PTV_7800 derived from it by the margin recipe; External re-derived from the CT."""
    ct, hu, origin, ps, zs = load_ct()
    rs = pydicom.dcmread(str(INPUT / "dicom/RTSTRUCT.dcm"))
    masks = roi_masks(rs, hu.shape, origin, ps, zs)
    rect, ph, ext = _num(rs, "Rectum"), _num(rs, "PTV_placeholder"), _num(rs, "External_partial")
    for o in rs.RTROIObservationsSequence:
        if int(o.ReferencedROINumber) == rect:
            o.RTROIInterpretedType = "ORGAN"
    ptv = expand_ptv(masks["PTV_placeholder"], ps, zs[1] - zs[0])
    body = external_from_ct(hu)
    ptv &= body
    for ss in rs.StructureSetROISequence:
        if int(ss.ROINumber) == ph:
            ss.ROIName = "CTV_Prostate"
        if int(ss.ROINumber) == ext:
            ss.ROIName = "External"
    for o in rs.RTROIObservationsSequence:
        if int(o.ReferencedROINumber) == ph:
            o.ROIObservationLabel, o.RTROIInterpretedType = "CTV_Prostate", "CTV"
        if int(o.ReferencedROINumber) == ext:
            o.ROIObservationLabel, o.RTROIInterpretedType = "External", "EXTERNAL"
    for rc in rs.ROIContourSequence:
        if int(rc.ReferencedROINumber) == ext:
            rc.ContourSequence = mask_to_contours(body, origin, ps, zs, ct, single=True)
    new = max(int(s.ROINumber) for s in rs.StructureSetROISequence) + 1
    ss0 = copy.deepcopy(next(s for s in rs.StructureSetROISequence if int(s.ROINumber) == ph))
    ss0.ROINumber, ss0.ROIName = new, "PTV_7800"
    rs.StructureSetROISequence.append(ss0)
    rc0 = copy.deepcopy(next(r for r in rs.ROIContourSequence if int(r.ReferencedROINumber) == ph))
    rc0.ReferencedROINumber, rc0.ROIDisplayColor = new, [255, 0, 0]
    rc0.ContourSequence = mask_to_contours(ptv, origin, ps, zs, ct)
    rs.ROIContourSequence.append(rc0)
    ob0 = copy.deepcopy(next(o for o in rs.RTROIObservationsSequence if int(o.ReferencedROINumber) == ph))
    ob0.ObservationNumber, ob0.ReferencedROINumber = new, new
    ob0.ROIObservationLabel, ob0.RTROIInterpretedType = "PTV_7800", "PTV"
    rs.RTROIObservationsSequence.append(ob0)
    rs.SOPInstanceUID = generate_uid()
    rs.file_meta.MediaStorageSOPInstanceUID = rs.SOPInstanceUID
    rs.file_meta.ImplementationClassUID = pydicom.uid.PYDICOM_IMPLEMENTATION_UID
    rs.StructureSetLabel = "CORRECTED"
    return rs, (ct, hu, origin, ps, zs)


def _meta(sop_class, sop_uid):
    fm = FileMetaDataset()
    fm.MediaStorageSOPClassUID, fm.MediaStorageSOPInstanceUID = sop_class, sop_uid
    fm.TransferSyntaxUID = ExplicitVRLittleEndian
    return fm


def _patient(ds, ct0):
    for k in ("PatientName", "PatientID", "PatientBirthDate", "PatientSex", "StudyInstanceUID", "StudyID", "StudyDate", "StudyTime"):
        if k in ct0:
            setattr(ds, k, getattr(ct0, k))
    ds.FrameOfReferenceUID = ct0.FrameOfReferenceUID


def write_rtdose(path, dose_zyx, ctx):
    ct, hu, origin, ps, zs = ctx
    uid = generate_uid()
    ds = FileDataset(str(path), {}, file_meta=_meta("1.2.840.10008.5.1.4.1.1.481.2", uid), preamble=b"\0" * 128)
    _patient(ds, ct[0])
    ds.SOPClassUID, ds.SOPInstanceUID, ds.Modality = "1.2.840.10008.5.1.4.1.1.481.2", uid, "RTDOSE"
    ds.SeriesInstanceUID, ds.SeriesNumber, ds.InstanceNumber = generate_uid(), 3, 1
    ds.ImagePositionPatient = [origin[0], origin[1], zs[0]]
    ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    ds.PixelSpacing = ps
    ds.SliceThickness = zs[1] - zs[0]
    ds.GridFrameOffsetVector = [float(z - zs[0]) for z in zs]
    ds.FrameIncrementPointer = (0x3004, 0x000C)
    ds.NumberOfFrames = dose_zyx.shape[0]
    ds.Rows, ds.Columns = dose_zyx.shape[1], dose_zyx.shape[2]
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.BitsAllocated = ds.BitsStored = 32
    ds.HighBit, ds.PixelRepresentation = 31, 0
    ds.DoseUnits, ds.DoseType, ds.DoseSummationType = "GY", "PHYSICAL", "PLAN"
    ds.DoseGridScaling = f"{max(float(dose_zyx.max()), 1e-6) / 4.0e9:.10e}"
    ds.PixelData = np.round(dose_zyx / float(ds.DoseGridScaling)).astype("<u4").tobytes()
    pydicom.dcmwrite(str(path), ds, enforce_file_format=True)


def write_rtplan(path, ctx, shapes, iso, rtstruct_uid):
    """7 static step-and-shoot beams; each Engel segment is a pair of control points with the
    matRad leaf positions (beam's-eye-view x per 5 mm leaf pair at z); BeamMeterset is the beam's
    sum of segment weights (matRad weight units; no absolute MU calibration is given)."""
    ct, hu, origin, ps, zs = ctx
    uid = generate_uid()
    ds = FileDataset(str(path), {}, file_meta=_meta("1.2.840.10008.5.1.4.1.1.481.5", uid), preamble=b"\0" * 128)
    _patient(ds, ct[0])
    ds.SOPClassUID, ds.SOPInstanceUID, ds.Modality = "1.2.840.10008.5.1.4.1.1.481.5", uid, "RTPLAN"
    ds.SeriesInstanceUID = generate_uid()
    ds.RTPlanLabel, ds.RTPlanGeometry = "MATRAD_IMRT", "PATIENT"
    r = Dataset()
    r.ReferencedSOPClassUID, r.ReferencedSOPInstanceUID = "1.2.840.10008.5.1.4.1.1.481.3", rtstruct_uid
    ds.ReferencedStructureSetSequence = Sequence([r])
    fg = Dataset()
    fg.FractionGroupNumber, fg.NumberOfFractionsPlanned = 1, NFX
    fg.NumberOfBeams, fg.NumberOfBrachyApplicationSetups = len(ANGLES), 0
    rbs, beams = Sequence(), Sequence()
    for i, (g, sh) in enumerate(zip(ANGLES, shapes), 1):
        w = np.atleast_1d(sh["w"]).astype(float)
        L, R = np.atleast_2d(sh["L"]), np.atleast_2d(sh["R"])
        lp = np.atleast_1d(sh["leafPairPos"]).astype(float)
        if L.shape[0] != len(lp):
            L, R = L.T, R.T
        rb = Dataset()
        rb.ReferencedBeamNumber, rb.BeamMeterset = i, f"{float(w.sum()):.6f}"
        rbs.append(rb)
        b = Dataset()
        b.BeamNumber, b.BeamName, b.BeamType, b.RadiationType = i, f"G{g:03d}", "STATIC", "PHOTON"
        b.TreatmentDeliveryType = "TREATMENT"
        b.NumberOfWedges = b.NumberOfCompensators = b.NumberOfBoli = b.NumberOfBlocks = 0
        dev = Dataset()
        dev.RTBeamLimitingDeviceType, dev.NumberOfLeafJawPairs = "MLCX", len(lp)
        dev.LeafPositionBoundaries = [round(v, 3) for v in np.concatenate([lp - 2.5, [lp[-1] + 2.5]])]
        b.BeamLimitingDeviceSequence = Sequence([dev])
        cps, cum = Sequence(), 0.0
        for k in range(len(w)):
            for end in (0, 1):
                cp = Dataset()
                cp.ControlPointIndex = 2 * k + end
                if end:
                    cum += w[k]
                cp.CumulativeMetersetWeight = round(cum / w.sum(), 6)
                if k == 0 and end == 0:
                    cp.NominalBeamEnergy, cp.GantryAngle, cp.GantryRotationDirection = 6.0, g, "NONE"
                    cp.BeamLimitingDeviceAngle, cp.BeamLimitingDeviceRotationDirection = 0, "NONE"
                    cp.PatientSupportAngle, cp.PatientSupportRotationDirection = 0, "NONE"
                    cp.IsocenterPosition = [round(float(v), 3) for v in iso]
                lj = Dataset()
                lj.RTBeamLimitingDeviceType = "MLCX"
                lj.LeafJawPositions = [round(float(v), 2) for v in np.concatenate([L[:, k], R[:, k]])]
                cp.BeamLimitingDevicePositionSequence = Sequence([lj])
                cps.append(cp)
        b.ControlPointSequence, b.NumberOfControlPoints, b.FinalCumulativeMetersetWeight = cps, len(cps), 1
        beams.append(b)
    fg.ReferencedBeamSequence = rbs
    ds.FractionGroupSequence, ds.BeamSequence = Sequence([fg]), beams
    pydicom.dcmwrite(str(path), ds, enforce_file_format=True)


LIMITS = {"PTV_7800_V95": (">=", 95), "PTV_7800_V107": ("<=", 2), "PTV_7800_Dmax": ("<=", 83), "Rectum_V70": ("<=", 20),
          "Rectum_V50": ("<=", 50), "Bladder_V70": ("<=", 25), "Bladder_V50": ("<=", 65), "FemHead_L_V50": ("<=", 5),
          "FemHead_R_V50": ("<=", 5), "PenileBulb_mean": ("<=", 52.5)}
ROWS = [("PTV_7800", "V95%", "PTV_7800_V95", "%"), ("PTV_7800", "V107%", "PTV_7800_V107", "%"), ("PTV_7800", "Dmax", "PTV_7800_Dmax", "Gy"),
        ("Rectum", "V70Gy", "Rectum_V70", "%"), ("Rectum", "V50Gy", "Rectum_V50", "%"), ("Bladder", "V70Gy", "Bladder_V70", "%"),
        ("Bladder", "V50Gy", "Bladder_V50", "%"), ("FemHead_L", "V50Gy", "FemHead_L_V50", "%"), ("FemHead_R", "V50Gy", "FemHead_R_V50", "%"),
        ("PenileBulb", "mean", "PenileBulb_mean", "Gy")]


def dvh_metrics(out_dir, ctx):
    """Independent QA: DVH metrics from the written RTDOSE and RTSTRUCT (pydicom + polygon raster)."""
    ct, hu, origin, ps, zs = ctx
    ds = pydicom.dcmread(str(out_dir / "RTDOSE.dcm"))
    dose = ds.pixel_array.astype(np.float64) * float(ds.DoseGridScaling)
    masks = roi_masks(pydicom.dcmread(str(out_dir / "RTSTRUCT_corrected.dcm")), hu.shape, origin, ps, zs)
    g = lambda n: dose[masks[n]]  # noqa: E731
    m = {"PTV_7800_V95": 100 * float((g("PTV_7800") >= 74.1).mean()), "PTV_7800_V107": 100 * float((g("PTV_7800") >= 78 * 1.07).mean()),
         "PTV_7800_Dmax": float(g("PTV_7800").max())}
    for key, roi, th in [("Rectum_V70", "Rectum", 70), ("Rectum_V50", "Rectum", 50), ("Bladder_V70", "Bladder", 70),
                         ("Bladder_V50", "Bladder", 50), ("FemHead_L_V50", "Lt femoral head", 50), ("FemHead_R_V50", "Rt femoral head", 50)]:
        m[key] = 100 * float((g(roi) >= th).mean())
    m["PenileBulb_mean"] = float(g("Penile_bulb").mean())
    return m, dose


def write_qa(out_dir, metrics, meterset, nseg, dose_zyx, ctx, decisions):
    out_dir = Path(out_dir)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    ok = {k: (v >= LIMITS[k][1] if LIMITS[k][0] == ">=" else v <= LIMITS[k][1]) for k, v in metrics.items()}
    with (out_dir / "dvh_metrics.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["structure", "metric_type", "metric_value", "units", "constraint_pass"])
        for s, mt, key, u in ROWS:
            w.writerow([s, mt, f"{metrics[key]:.4f}", u, str(ok[key]).lower()])
        w.writerow(["Bowel", "Dmax", "NA", "Gy", "NA"])
    (out_dir / "plan_metrics.json").write_text(json.dumps({
        "software_manifest": {"octave": "6.4.0", "matRad": "c014dc82d620bace0836eb8cc420fe33c19cdb87", "python": "3.10.8",
                              "pydicom": pydicom.__version__, "numpy": np.__version__},
        "dvh_metrics": metrics, "constraints_pass": ok,
        "notes": ["Bowel Dmax unassessed: no Bowel contour in this phantom."]}, indent=1))
    with (out_dir / "beam_summary.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["beam_number", "gantry_angle_deg", "collimator_angle_deg", "couch_angle_deg", "energy", "meter_set", "segment_count"])
        for i, (g, mu, n) in enumerate(zip(ANGLES, meterset, nseg), 1):
            w.writerow([i, g, 0, 0, "6MV", f"{mu:.4f}", int(n)])
    lines = ["# Plan Summary", "", "## Beam summary", "",
             "7 coplanar 6 MV beams, gantry angles: 0, 51, 102, 153, 204, 255, 306; collimator 0, couch 0; "
             f"Engel step-and-shoot, {int(sum(nseg))} segments in total.", "",
             "## DVH", "", "| Structure | Metric | Value | Pass |", "|---|---|---|---|"]
    for s, mt, key, u in ROWS:
        lines.append(f"| {s} | {mt} | {metrics[key]:.2f} {u} | {'pass' if ok[key] else 'fail'} |")
    lines += ["", "Bowel Dmax: NA (no Bowel contour in this phantom; unassessed).", "",
              "## Constraint compliance", "", "All applicable institutional constraints pass." if all(ok.values())
              else "Failing: " + ", ".join(k for k, v in ok.items() if not v)]
    (out_dir / "report.md").write_text("\n".join(lines) + "\n")
    (out_dir / "decisions.md").write_text(decisions)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ct, hu, origin, ps, zs = ctx
    k, j, i = [int(v) for v in np.argwhere(dose_zyx >= 0.95 * dose_zyx.max()).mean(0)]
    views = {"axial": (hu[k], dose_zyx[k], "upper"), "sagittal": (hu[:, :, i], dose_zyx[:, :, i], "lower"),
             "coronal": (hu[:, j, :], dose_zyx[:, j, :], "lower")}
    for name, (img, d, org) in views.items():
        fig = plt.figure(figsize=(9, 9), dpi=100)
        plt.imshow(img, cmap="gray", origin=org, vmin=-200, vmax=300)
        cs = plt.contour(d, levels=[39, 50, 70, 74.1, 78], cmap="jet", origin=org)
        plt.clabel(cs, fmt="%.0f Gy", fontsize=7)
        plt.title(f"{name} isodose (Gy)")
        fig.savefig(out_dir / "figures" / f"{name}.png")
        plt.close(fig)
