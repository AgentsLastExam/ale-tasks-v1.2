"""Score a prostate IMRT bundle: binary, every check must pass (see CHECKS below); verify.py adds
the Judge's review of the written QA and figures once every check here has passed.

Runs under the environment's own Python 3.10 (/opt/rtplan-matrad, pydicom 3.0.1, NumPy 2.2.6,
SciPy 1.15.3, scikit-image 0.25.2, Pillow 12.2.0) in the separate verifier, started by verify.py
with -I. It reads only regular files from the collected output/ and this verifier's own copies
of the inputs (assets/), never imports or runs anything the agent wrote, and writes a JSON result.

Checks (all required; v1.1 summed 98 points and passed at 70):
- files: the 12 required outputs are regular, non-empty files (links are not collected).
- dicom: RTPLAN, RTDOSE and RTSTRUCT parse, and all carry the CT's FrameOfReferenceUID.
- beams (v1.1 G1): 7 beams at the 7 gantry angles within 0.5 deg, 6 MV, one isocenter.
- rtdose_grid: RTDOSE sits on the CT's 3 mm voxels and covers the body (more than 3 voxels inside
  the recipe External). Frame z positions come from GridFrameOffsetVector (relative, or absolute
  when its first value is the IPP z), uniform, ascending or descending; SliceThickness only when
  there is no GridFrameOffsetVector (v1.1 read SliceThickness unconditionally).
- structures: Rectum is ORGAN; the PTV (found by alias) overlaps the verifier's own application of
  the margin recipe to the input CTV with Dice >= PTV_DICE_MIN and passes the shape tests in
  ptv_shape_notes; the External (alias External/BODY, type EXTERNAL) covers >= 95% of the original
  BODY; every other input structure is carried over unchanged (its rasterised mask differs from
  the input's in at most 0.5% of its voxels). At least 95% of External lies in the CT recipe.
- qa_files: three PNGs >= 800x800 and not blank; beam_summary.csv with 7 rows whose gantry
  angle, meter set and segment count match RTPLAN's beams; report.md with a beam, a DVH and a
  constraint-compliance section; decisions.md <= 500 words; plan_metrics.json with data.
  verify.py also checks substantive written QA against the verified plan and metrics.
- replay: replay_state.mat (MATLAB v5/v7) holds the contract's variables, and
  reshape(dij_physicalDose * w_replay, dij_dimensions) * nFractions equals RTDOSE within
  REPLAY_MAX_ABS at every voxel of the comparison region: voxels more than 3 voxels (9 mm) inside
  both the verifier's External (the recipe applied to the CT) and the union of the submitted
  structures. v1.1 compared only the global maximum and mean, so a voxel-shuffled replay passed.
- rtplan_fluence: per beam, sum over MLC segments of (segment meterset x open area fraction of
  each 5 mm bixel) reproduces w_replay up to one scale factor common to all beams (relative L2
  error <= PLAN_FLUENCE_MAX_REL_ERR). Any MU calibration is accepted; the leaf coordinate
  convention (signs of X and Y relative to matRad's beam's-eye view) and the reading of the
  control points (READINGS: pairs, or each control point's leaves holding until the next, as
  matRad writes, or covering the interval that ends at it) are taken as the best combination,
  the same for all beams.
- segments: at most MAX_SEGMENTS_PER_BEAM segments (control-point intervals that deliver
  meterset) per beam. This tests compactness, not the sequencing method or level count.
- dose_authenticity: recompute.m recomputes the dose with matRad c014dc82 (SVDPB, the shipped
  machine, the 3 mm CT grid, dij sampling off) from the verifier's CT import, the RTPLAN
  isocenter and the replay's gantry angles, ray positions and w_replay, in the voxels of the
  submitted structures (the cst a plan from this RTSTRUCT computes in; matRad treats the rest of
  the CT as vacuum); RTDOSE must agree with it (DOSE_* tolerances) in the comparison region.
  The verifier never uses the agent's dij for this.
- constraints: the 10 applicable institutional limits and NORMS (the body maximum at most 107% of
  the prescription, a separate acceptance requirement) hold on the verifier's DVH of its
  own recomputed dose (the submitted contours rasterised by voxel centre, even-odd), each within
  0.5 %-point / 0.5 Gy. On honest plans RTDOSE and the recomputation give the same metrics to
  about 0.1; evaluating the recomputation stops edits of RTDOSE inside the dose tolerances.
- dvh_csv: each required metric appears exactly once, within 0.5 of the verifier's value; rows
  that are not a required metric are ignored (v1.1 voided the CSV on one unparseable label).
"""
from __future__ import annotations

import argparse
import csv
import io
import itertools
import json
import math
import os
import re
import stat
import subprocess
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pydicom
import scipy.io as sio
import scipy.sparse as sps
from PIL import Image
from scipy import ndimage as ndi
from skimage.draw import polygon as skpoly

warnings.filterwarnings("ignore")

BASE = Path("/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base")
REQUIRED = [
    "RTPLAN.dcm", "RTDOSE.dcm", "RTSTRUCT_corrected.dcm", "replay_state.mat",
    "dvh_metrics.csv", "plan_metrics.json", "beam_summary.csv",
    "figures/axial.png", "figures/sagittal.png", "figures/coronal.png",
    "report.md", "decisions.md",
]
ANGLES = [0.0, 51.0, 102.0, 153.0, 204.0, 255.0, 306.0]
NFX = 39
BIXEL_MM = 5.0
GRID_MM = 3.0

# Valid rasterisations of the recipe: 1.0 (same kernel), 0.966 (1 mm distance transform), 0.970
# (CTV with boundary pixels), 0.934 (in-plane margin copied to +/- 2 slices); wrong: uniform 5 mm
# 0.906, v1.1's gold PTV_68 0.898, uniform 10 mm 0.848, the unexpanded CTV 0.702.
PTV_DICE_MIN = 0.92
PTV_MAX_OUTSIDE = 0.02  # valid rasterisations 0; in-plane margin copied to +/- 2 slices 0.0105
PTV_MAX_POSTERIOR_EXCESS = 0.6
PTV_MAX_ANTERIOR_MISSING = 0.1
MAX_SEGMENTS_PER_BEAM = 25
REPLAY_MAX_ABS = 0.01  # Gy; honest replays 0.000 (32-bit RTDOSE) to 0.0006 (16-bit)
EXTERNAL_COVERAGE_MIN = 0.95  # recipe External 0.9995; v1.1's clipped External_partial 0.858
UNCHANGED_MAX_DIFF = 0.005
CONSTRAINT_TOL = 0.5
CSV_TOL = 0.5
PLAN_FLUENCE_MAX_REL_ERR = 0.01
# RTDOSE vs a dose that should be the same plan's dose, Gy, in the comparison region. matRad's
# default dij sampling keeps each voxel's far tail (> 23.5 mm from a bixel's axis) by chance and at
# the cluster's maximum, so a sampled dose differs from the unsampled recomputation by up to ~1%
# of the maximum: two honest plans (seed 42) max 0.79 / 0.89 Gy, 99.9th percentile 0.43 / 0.47 Gy,
# median ratio above half the maximum 1.00000 / 1.00003; seed 7 max 0.70 Gy. RTDOSE x 1.01 gives
# p99.9 1.07 Gy and ratio 1.010; computing with an External one voxel smaller gives ratio 1.012.
DOSE_MAX_ABS = 2.0
DOSE_P999_ABS = 1.0
DOSE_MAX_SCALE_DEV = 0.005  # |median(RTDOSE / recomputed) - 1| over voxels above half the maximum
COMPARE_EROSION_VOXELS = 3
MAX_BIXELS = 5000  # honest plans: 2110

# key: (canonical ROI, metric, dose threshold Gy, operator, limit, unit)
CONSTRAINTS = {
    "PTV_7800_V95": ("PTV_7800", "V", 78.0 * 0.95, ">=", 95.0, "%"),
    "PTV_7800_V107": ("PTV_7800", "V", 78.0 * 1.07, "<=", 2.0, "%"),
    "PTV_7800_Dmax": ("PTV_7800", "Dmax", None, "<=", 83.0, "Gy"),
    "Rectum_V70": ("Rectum", "V", 70.0, "<=", 20.0, "%"),
    "Rectum_V50": ("Rectum", "V", 50.0, "<=", 50.0, "%"),
    "Bladder_V70": ("Bladder", "V", 70.0, "<=", 25.0, "%"),
    "Bladder_V50": ("Bladder", "V", 50.0, "<=", 65.0, "%"),
    "FemHead_L_V50": ("FemHead_L", "V", 50.0, "<=", 5.0, "%"),
    "FemHead_R_V50": ("FemHead_R", "V", 50.0, "<=", 5.0, "%"),
    "PenileBulb_mean": ("PenileBulb", "mean", None, "<=", 52.5, "Gy"),
}
UNASSESSED = {"Bowel_Dmax": ("Bowel", "Dmax", None, "<=", 50.0, "Gy")}  # no Bowel in this phantom
NORMS = {"External_Dmax": ("External", "Dmax", None, "<=", round(78.0 * 1.07, 2), "Gy")}

# One alias table for RTSTRUCT ROI names and CSV structure names (the instruction's list).
ROI_ALIASES = {
    "PTV_7800": ("PTV_7800", "PTV", "PTV_68", "PTV_Prostate_7800"),
    "CTV": ("CTV", "PTV_placeholder", "CTV_Prostate", "CTV_Prostate+SV", "CTV_Prostate_SV"),
    "Rectum": ("Rectum",),
    "Bladder": ("Bladder",),
    "FemHead_L": ("FemHead_L", "Lt femoral head", "Left femoral head"),
    "FemHead_R": ("FemHead_R", "Rt femoral head", "Right femoral head"),
    "Bowel": ("Bowel", "BowelBag", "Bowel_bag"),
    "PenileBulb": ("PenileBulb", "Penile_bulb", "Penile bulb"),
    "External": ("External", "BODY"),
}
# Input ROIs that are not one of the three defects; Rectum's contours must stay too.
CARRIED_OVER = ("Rectum", "Penile_bulb", "Lymph Nodes", "Rt femoral head", "prostate_bed", "PTV_56",
                "Bladder", "Lt femoral head")


def norm(name: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(name)).casefold()


def canonical_roi(name: str) -> str | None:
    n = norm(name)
    for key, aliases in ROI_ALIASES.items():
        if any(norm(a) == n for a in aliases):
            return key
    return None


class Reject(Exception):
    """The agent's file cannot be scored; the message is the reason (the check fails)."""


def check(ok: bool, notes=(), **values) -> dict:
    return {"ok": bool(ok), "notes": list(notes), **values}


def index_rois(rois, notes):
    indexed = {}
    for roi in rois:
        key = canonical_roi(roi['name']) or norm(roi['name'])
        target_type = {'PTV_7800': 'PTV', 'CTV': 'CTV'}.get(key)
        if target_type and roi['type'] != target_type:
            notes.append(f"{roi['name']}: expected RTROIInterpretedType {target_type}")
        if key in indexed:
            other = indexed[key]
            if other['type'] != roi['type'] or not np.array_equal(other['mask'], roi['mask']):
                notes.append(f"conflicting ROIs for {key}: #{other['number']} and #{roi['number']}")
        else:
            indexed[key] = roi
    return indexed


def body_extent(mask, original, recipe):
    coverage = np.count_nonzero(mask & original) / original.sum()
    precision = np.count_nonzero(mask & recipe) / max(1, mask.sum())
    return coverage, precision


# ------------------------------------------------------------------------------------- CT grid
class Grid:
    """The planning CT's voxel grid, arrays indexed (z, y, x); DICOM patient coordinates in mm."""

    def __init__(self, ct_dir: Path):
        slices = [pydicom.dcmread(str(p)) for p in sorted(ct_dir.glob("*.dcm"))]
        slices.sort(key=lambda s: float(s.ImagePositionPatient[2]))
        self.hu = np.stack([s.pixel_array.astype(np.float64) * float(s.RescaleSlope) + float(s.RescaleIntercept)
                            for s in slices])
        self.x0, self.y0 = float(slices[0].ImagePositionPatient[0]), float(slices[0].ImagePositionPatient[1])
        self.dy, self.dx = (float(v) for v in slices[0].PixelSpacing)
        self.z = np.array([float(s.ImagePositionPatient[2]) for s in slices])
        self.dz = float(self.z[1] - self.z[0])
        assert np.allclose(np.diff(self.z), self.dz) and self.dx == self.dy == self.dz == GRID_MM
        self.shape = self.hu.shape
        self.for_uid = str(slices[0].FrameOfReferenceUID)

    def slice_index(self, z: float) -> int | None:
        k = int(round((z - self.z[0]) / self.dz))
        if 0 <= k < len(self.z) and abs(self.z[k] - z) <= 0.1:
            return k
        return None


# ------------------------------------------------------------------------------------- RTSTRUCT
def read_rtstruct(ds) -> list[dict]:
    """ROIs as dicts {number, name, type, contours: [(N, 3) arrays]} (raises on a malformed file)."""
    rois = {}
    for ss in ds.StructureSetROISequence:
        if int(ss.ROINumber) in rois:
            raise Reject(f"duplicate ROINumber {ss.ROINumber}")
        rois[int(ss.ROINumber)] = {"number": int(ss.ROINumber), "name": str(ss.ROIName), "type": "", "contours": []}
    for obs in getattr(ds, "RTROIObservationsSequence", []):
        num = int(obs.ReferencedROINumber)
        if num in rois:
            rois[num]["type"] = str(getattr(obs, "RTROIInterpretedType", "") or "").strip().upper()
    for rc in getattr(ds, "ROIContourSequence", []):
        num = int(rc.ReferencedROINumber)
        if num not in rois:
            continue
        for c in getattr(rc, "ContourSequence", []) or []:
            gtype = str(getattr(c, "ContourGeometricType", "CLOSED_PLANAR") or "CLOSED_PLANAR").upper()
            pts = np.asarray([float(v) for v in c.ContourData], float)
            if gtype in ("POINT",) or pts.size < 9 or pts.size % 3:
                continue
            rois[num]["contours"].append(pts.reshape(-1, 3))
    return list(rois.values())


def rasterize(contours, grid: Grid) -> tuple[np.ndarray, int]:
    """Voxel-centre rasterisation on the CT grid, even-odd across a slice's contours.
    Returns the mask and the number of contours not on a CT slice plane (skipped)."""
    m = np.zeros(grid.shape, bool)
    off = 0
    for pts in contours:
        if not np.all(np.isfinite(pts)) or np.ptp(pts[:, 2]) > 0.1:
            off += 1
            continue
        k = grid.slice_index(float(pts[0, 2]))
        if k is None:
            off += 1
            continue
        rr, cc = skpoly((pts[:, 1] - grid.y0) / grid.dy, (pts[:, 0] - grid.x0) / grid.dx, shape=grid.shape[1:])
        s = np.zeros(grid.shape[1:], bool)
        s[rr, cc] = True
        m[k] ^= s
    return m, off


def dice(a: np.ndarray, b: np.ndarray) -> float:
    s = int(a.sum()) + int(b.sum())
    return 2.0 * int((a & b).sum()) / s if s else 0.0


def shift(mask: np.ndarray, off) -> np.ndarray:
    """out[p] = mask[p - off], zero outside."""
    out = np.zeros_like(mask)
    src = tuple(slice(max(0, -o), mask.shape[i] - max(0, o)) for i, o in enumerate(off))
    dst = tuple(slice(max(0, o), mask.shape[i] - max(0, -o)) for i, o in enumerate(off))
    out[dst] = mask[src]
    return out


def recipe_ptv(ctv: np.ndarray, grid: Grid, margin=7.0, posterior=5.0, sign=1) -> np.ndarray:
    """CTV + 7 mm, 5 mm towards posterior (+y in DICOM patient coordinates for this head-first
    supine CT; the rectum lies there), 3D, on the 3 mm CT grid: the union of the CTV shifted by
    every voxel offset inside the anisotropic margin (a half sphere anteriorly, a half ellipsoid
    with a 5 mm y semi-axis posteriorly). sign=-1 reduces the anterior side instead."""
    out = np.zeros_like(ctv)
    r = [int(math.floor(margin / d)) for d in (grid.dz, grid.dy, grid.dx)]
    for oz in range(-r[0], r[0] + 1):
        for oy in range(-r[1], r[1] + 1):
            for ox in range(-r[2], r[2] + 1):
                z, y, x = oz * grid.dz, oy * grid.dy, ox * grid.dx
                if y * sign > 0:
                    inside = (x / margin) ** 2 + (z / margin) ** 2 + (y / posterior) ** 2 <= 1 + 1e-9
                else:
                    inside = x * x + y * y + z * z <= margin * margin + 1e-9
                if inside:
                    out |= shift(ctv, (oz, oy, ox))
    return out


def ptv_shape_notes(ptv: np.ndarray, ctv: np.ndarray, ref: np.ndarray, grid: Grid, info: dict) -> list[str]:
    """Shape tests beyond Dice, against the recipe PTV (ref) on the CT grid:
    - all of ref but its outermost voxel layer (6-connected erosion) is inside the PTV, so no voxel
      deeper than the boundary layer can be carved out (a carved hot or cold spot);
    - at most PTV_MAX_OUTSIDE of the PTV's voxels lie beyond ref grown by one voxel;
    - posterior margin: of the voxels a uniform 7 mm margin adds behind the recipe's 5 mm posterior
      margin, the PTV holds at most PTV_MAX_POSTERIOR_EXCESS (uniform 7 mm, flipped or z-axis rules
      hold 0.69-1.0; valid rasterisations 0-0.51);
    - anterior margin: of the voxels the recipe adds anteriorly beyond 5 mm, the PTV misses at most
      PTV_MAX_ANTERIOR_MISSING (a flipped rule, uniform 6 mm or a 6-connected two-step dilation miss
      0.84-1.0; valid rasterisations 0)."""
    cross = ndi.generate_binary_structure(3, 1)
    core = ndi.binary_erosion(ref, structure=cross)
    shell = ndi.binary_dilation(ref, structure=cross)
    post_extra = recipe_ptv(ctv, grid, 7.0, 7.0) & ~ref
    ant_extra = ref & ~recipe_ptv(ctv, grid, 7.0, 5.0, sign=-1)
    missing_core = int((core & ~ptv).sum())
    outside = float((ptv & ~shell).sum() / max(1, ptv.sum()))
    post = float((ptv & post_extra).sum() / max(1, post_extra.sum()))
    ant = float((ant_extra & ~ptv).sum() / max(1, ant_extra.sum()))
    info.update(missing_core_voxels=missing_core, outside_grown_recipe=round(outside, 4),
                posterior_excess=round(post, 3), anterior_missing=round(ant, 3))
    notes = []
    if missing_core:
        notes.append(f"PTV lacks {missing_core} voxels of the recipe PTV's interior (its outermost layer excepted)")
    if outside > PTV_MAX_OUTSIDE:
        notes.append(f"{100 * outside:.1f}% of the PTV lies beyond the recipe PTV grown by one voxel")
    if post > PTV_MAX_POSTERIOR_EXCESS:
        notes.append(f"PTV holds {100 * post:.0f}% of the voxels a 7 mm posterior margin would add (posterior margin is 5 mm)")
    if ant > PTV_MAX_ANTERIOR_MISSING:
        notes.append(f"PTV misses {100 * ant:.0f}% of the recipe's anterior 7 mm margin")
    return notes


def recipe_external(grid: Grid) -> np.ndarray:
    """repair_recipes.md: HU > -350, largest 3D component, 1-voxel closing, holes filled per slice."""
    body = grid.hu > -350
    lab, n = ndi.label(body)
    body = lab == (1 + int(np.argmax(ndi.sum(body, lab, range(1, n + 1)))))
    body = ndi.binary_closing(np.pad(body, 1), structure=ndi.generate_binary_structure(3, 1))[1:-1, 1:-1, 1:-1] | body
    for k in range(body.shape[0]):
        body[k] = ndi.binary_fill_holes(body[k])
    return body


# ------------------------------------------------------------------------------------- RTDOSE
def load_rtdose_on_grid(ds, grid: Grid):
    """The RTDOSE in Gy on the CT grid (z, y, x) and the mask of CT voxels it covers."""
    if str(getattr(ds, "Modality", "")).upper() != "RTDOSE":
        raise Reject(f"RTDOSE.dcm has Modality {getattr(ds, 'Modality', None)!r}")
    units = str(getattr(ds, "DoseUnits", "GY") or "GY").strip().upper()
    if units != "GY":
        raise Reject(f"DoseUnits {units!r}, expected GY")
    pix = np.asarray(ds.pixel_array, dtype=np.float64)
    nframes = int(getattr(ds, "NumberOfFrames", 1) or 1)
    if pix.ndim == 2:
        pix = pix[None]
    if pix.ndim != 3 or pix.shape[0] != nframes:
        raise Reject(f"RTDOSE pixel array shape {pix.shape} does not match NumberOfFrames {nframes}")
    scale = float(ds.DoseGridScaling) if "DoseGridScaling" in ds else 1.0
    dose = pix * scale
    if not np.isfinite(dose).all():
        raise Reject("RTDOSE has non-finite values")
    iop = [float(v) for v in ds.ImageOrientationPatient]
    if not np.allclose(iop, [1, 0, 0, 0, 1, 0], atol=1e-4):
        raise Reject(f"RTDOSE ImageOrientationPatient {iop}, expected the CT's [1, 0, 0, 0, 1, 0]")
    ipp = [float(v) for v in ds.ImagePositionPatient]
    dy, dx = (float(v) for v in ds.PixelSpacing)
    if abs(dx - grid.dx) > 0.01 or abs(dy - grid.dy) > 0.01:
        raise Reject(f"RTDOSE PixelSpacing {[dy, dx]}, expected the CT's 3 mm")
    note = ""
    gfov = getattr(ds, "GridFrameOffsetVector", None)
    if gfov is not None and len(gfov) > 0:
        off = np.asarray([float(v) for v in gfov], float)
        if len(off) != nframes:
            raise Reject(f"GridFrameOffsetVector has {len(off)} values for {nframes} frames")
        if off[0] != 0 and abs(off[0] - ipp[2]) < 1e-3:
            zs = off  # absolute frame positions
            note = "GridFrameOffsetVector read as absolute z"
        else:
            zs = ipp[2] + off
    elif nframes == 1:
        zs = np.array([ipp[2]])
    elif getattr(ds, "SliceThickness", None) not in (None, ""):
        zs = ipp[2] + float(ds.SliceThickness) * np.arange(nframes)
        note = "no GridFrameOffsetVector: frames spaced by SliceThickness"
    else:
        raise Reject("RTDOSE has neither GridFrameOffsetVector nor SliceThickness for its frames")
    if nframes > 1:
        steps = np.diff(zs)
        if np.ptp(steps) > 0.01 or abs(abs(steps[0]) - grid.dz) > 0.01:
            raise Reject(f"RTDOSE frame spacing not a uniform 3 mm (steps {np.unique(np.round(steps, 3))[:5]})")
    ks = [grid.slice_index(float(z)) for z in zs]
    i0, j0 = (ipp[0] - grid.x0) / grid.dx, (ipp[1] - grid.y0) / grid.dy
    if abs(i0 - round(i0)) > 0.01 or abs(j0 - round(j0)) > 0.01 or any(k is None for k in ks):
        raise Reject(f"RTDOSE voxels are not on the CT's voxel centres (origin {ipp})")
    i0, j0 = int(round(i0)), int(round(j0))
    out = np.zeros(grid.shape)
    covered = np.zeros(grid.shape, bool)
    ny, nx = grid.shape[1:]
    rows, cols = dose.shape[1:]
    ya, yb = max(0, j0), min(ny, j0 + rows)
    xa, xb = max(0, i0), min(nx, i0 + cols)
    for f, k in enumerate(ks):
        if ya < yb and xa < xb:
            out[k, ya:yb, xa:xb] = dose[f, ya - j0:yb - j0, xa - i0:xb - i0]
            covered[k, ya:yb, xa:xb] = True
    return out, covered, note


# ------------------------------------------------------------------------------------- DVH
def metric(kind, mask, dose, threshold):
    d = dose[mask]
    if kind == "V":
        return 100.0 * float((d >= threshold).mean())
    if kind == "Dmax":
        return float(d.max())
    return float(d.mean())


def passes(value, op, limit, tol):
    return value >= limit - tol if op == ">=" else value <= limit + tol


# ------------------------------------------------------------------------------------- CSV
def csv_metric_key(structure: str, label: str) -> str:
    """v1.1's metric-label grammar; raises ValueError on a label it cannot read."""
    roi = canonical_roi(structure) or norm(structure)
    match = re.fullmatch(
        r"\s*([^()]+?)\s*(?:\(\s*(<=|>=|≤|≥)\s*"
        r"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"
        r"\s*(%|Gy)\s*\))?\s*",
        label, re.IGNORECASE,
    )
    if match is None:
        raise ValueError(f"unreadable metric label {label!r}")
    name, operator, limit, units = match.groups()
    name = norm(name)
    aliases = {"dmax": "Dmax", "maximumdose": "Dmax", "mean": "mean", "dmean": "mean", "meandose": "mean"}
    for volume in ("V95", "V107") if roi == "PTV_7800" else ("V70", "V50"):
        aliases[volume.casefold()] = volume
        aliases[volume.casefold() + ("%" if roi == "PTV_7800" else "gy")] = volume
    key = f"{roi}_{aliases.get(name, name)}"
    spec = CONSTRAINTS.get(key) or UNASSESSED.get(key)
    if operator is not None and spec is not None:
        op = operator.replace("≤", "<=").replace("≥", ">=")
        if op != spec[3] or float(limit) != spec[4] or units.casefold() != spec[5].casefold():
            raise Reject(f"constraint annotation {label!r} disagrees with the institutional limit")
    return key


def check_csv(path: Path, computed: dict) -> dict:
    notes = []
    try:
        text = path.read_bytes().decode("utf-8-sig")
        reader = csv.reader(io.StringIO(text, newline=""))
        rows = [r for r in reader]
    except Exception as exc:
        return check(False, [f"dvh_metrics.csv unreadable: {exc}"])
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return check(False, ["dvh_metrics.csv is empty"])
    header = [c.strip() for c in rows[0]]
    columns = ["structure", "metric_type", "metric_value", "units", "constraint_pass"]
    if sorted(header) != sorted(columns):
        return check(False, [f"dvh_metrics.csv header {header}: expected the five template columns once each"])
    idx = {c: header.index(c) for c in columns}
    declared, statuses, seen, ignored = {}, {}, set(), 0
    for r in rows[1:]:
        if len(r) != len(header):
            ignored += 1
            continue
        cell = {c: r[i].strip() for c, i in idx.items()}
        try:
            key = csv_metric_key(cell["structure"], cell["metric_type"])
        except ValueError:
            ignored += 1
            continue
        except Reject as exc:
            return check(False, [str(exc)])
        if key not in CONSTRAINTS and key not in UNASSESSED:
            ignored += 1
            continue
        if key in seen:
            return check(False, [f"metric {key} appears more than once"])
        seen.add(key)
        if key in UNASSESSED:
            if cell["metric_value"].casefold() not in ("na", "n/a") or cell["constraint_pass"].casefold() not in ("na", "n/a") \
                    or cell["units"].casefold() not in ("gy", "na", "n/a"):
                return check(False, [f"{key}: the absent Bowel takes NA value, NA pass and Gy/NA units"])
            continue
        if any(not v for v in cell.values()):
            return check(False, [f"{key}: empty field"])
        try:
            value = float(cell["metric_value"])
        except ValueError:
            return check(False, [f"{key}: value {cell['metric_value']!r} is not a number"])
        if not math.isfinite(value):
            return check(False, [f"{key}: value is not finite"])
        if cell["units"].casefold() != CONSTRAINTS[key][5].casefold():
            return check(False, [f"{key}: units {cell['units']!r}, expected {CONSTRAINTS[key][5]}"])
        declared[key] = value
        status = cell["constraint_pass"].casefold()
        if status in ("true", "1", "yes", "y", "pass", "passed", "met", "ok"):
            statuses[key] = True
        elif status in ("false", "0", "no", "n", "fail", "failed", "unmet", "not met"):
            statuses[key] = False
        else:
            return check(False, [f"{key}: unknown constraint_pass {status!r}"])
    missing = sorted(set(CONSTRAINTS) - set(declared))
    if missing:
        return check(False, [f"missing required metrics: {missing}"])
    bad = []
    for key, value in declared.items():
        op, limit = CONSTRAINTS[key][3:5]
        if statuses[key] != passes(value, op, limit, 0):
            bad.append(f"{key}: constraint_pass contradicts CSV value {value} and nominal limit {op} {limit}")
        if computed.get(key) is None or abs(value - computed[key]) > CSV_TOL:
            bad.append(f"{key}: CSV {value:.3f} vs verifier {computed.get(key)}")
    if ignored:
        notes.append(f"{ignored} supplemental row(s) ignored")
    return check(not bad, bad + notes, declared=declared, statuses=statuses)


# ------------------------------------------------------------------------------------- report
def reencode_for_judge(path: Path, destination: Path) -> str | None:
    """The figure as an RGB PNG at most 2048 px on its longer side (transparency on white), for
    the Judge; the reason when it cannot be decoded."""
    try:
        Image.MAX_IMAGE_PIXELS = 200_000_000
        with Image.open(path) as image:
            image.load()
            if image.mode in ("RGBA", "LA", "P", "PA") or "transparency" in image.info:
                rgba = image.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.getchannel("A"))
            else:
                flat = image.convert("RGB")
        flat.thumbnail((2048, 2048))
        flat.save(destination, format="PNG")
    except Exception as exc:
        return f"{path.name} cannot be decoded: {type(exc).__name__}: {str(exc)[:200]}"
    return None


def check_png(path: Path) -> str | None:
    try:
        Image.MAX_IMAGE_PIXELS = 200_000_000
        with Image.open(path) as im:
            if im.format != "PNG":
                return f"{path.name} is {im.format}, not PNG"
            w, h = im.size
            if min(w, h) < 800:
                return f"{path.name} is {w}x{h}, smaller than 800x800"
            step = max(1, int(math.sqrt(w * h / 1_000_000)))
            a = np.asarray(im.convert("RGB"))[::step, ::step].reshape(-1, 3)
    except Exception as exc:
        return f"{path.name} unreadable: {exc}"
    colors, counts = np.unique(a, axis=0, return_counts=True)
    if len(colors) < 16 or 1 - counts.max() / len(a) < 0.05:
        return f"{path.name} is blank ({len(colors)} colours, {100 * (1 - counts.max() / len(a)):.1f}% off the main colour)"
    return None


def _matches_written(written: str, value: float) -> bool:
    """A meterset copied into the summary: equal to the RTPLAN value at the written precision,
    or within 2% (another rounding)."""
    try:
        x = float(written)
    except ValueError:
        return False
    if not math.isfinite(x):
        return False
    decimals = len(written.strip().split(".")[1]) if "." in written and "e" not in written.lower() else 0
    if abs(x - round(value, decimals)) <= 0.5 * 10 ** -decimals + 1e-9:
        return True
    return abs(x - value) <= 0.02 * abs(value)


def check_beam_summary(path: Path, plan: dict | None) -> list[str]:
    """beam_summary.csv: one row per RTPLAN beam, with its gantry angle (0.5 deg), meterset and
    segment count (control-point intervals that deliver meterset)."""
    try:
        rows = list(csv.reader(io.StringIO(path.read_bytes().decode("utf-8-sig", "replace"))))
    except Exception as exc:
        return [f"beam_summary.csv unreadable: {exc}"]
    rows = [[c.strip() for c in r] for r in rows if any(c.strip() for c in r)]
    if len(rows) - 1 != 7:
        return [f"beam_summary.csv has {len(rows) - 1} data rows, expected 7"]
    header = [h.casefold().replace("_", " ") for h in rows[0]]
    col = {}
    for key, pattern in (("gantry", r"gantry"), ("mu", r"meter|monitor|\bmu\b"), ("segments", r"segment")):
        found = [i for i, h in enumerate(header) if re.search(pattern, h)]
        if len(found) != 1:
            return [f"beam_summary.csv needs one {key} column (header {rows[0]})"]
        col[key] = found[0]
    if plan is None:
        return ["not computed: beam_summary.csv cannot be compared with an unreadable RTPLAN"]
    counts = segment_counts(plan)
    notes, used = [], set()
    for b in plan["beams"]:
        match = []
        for i, r in enumerate(rows[1:]):
            try:
                a = float(r[col["gantry"]])
            except (ValueError, IndexError):
                continue
            if abs((a - b["gantry"] + 180) % 360 - 180) <= 0.5:
                match.append(i)
        if len(match) != 1 or match[0] in used:
            notes.append(f"beam_summary.csv: no single row for the beam at gantry {b['gantry']}")
            continue
        used.add(match[0])
        r = rows[1 + match[0]]
        if b["meterset"] is None or len(r) <= max(col.values()) or not _matches_written(r[col["mu"]], b["meterset"]):
            notes.append(f"beam_summary.csv: gantry {b['gantry']} meter set {r[col['mu']] if len(r) > col['mu'] else None} "
                         f"is not RTPLAN's BeamMeterset {b['meterset']}")
        try:
            n = float(r[col["segments"]])
        except (ValueError, IndexError):
            n = None
        if n != counts[round(b["gantry"], 1)]:
            notes.append(f"beam_summary.csv: gantry {b['gantry']} segment count {n} is not RTPLAN's {counts[round(b['gantry'], 1)]}")
    return notes


def check_qa(out: Path, plan: dict | None) -> dict:
    notes = []
    for name in ("axial", "sagittal", "coronal"):
        problem = check_png(out / "figures" / f"{name}.png")
        if problem:
            notes.append(problem)
    notes += check_beam_summary(out / "beam_summary.csv", plan)
    return check_written_qa(out, notes)


def populated(value):
    if isinstance(value, (list, dict)):
        return any(populated(item) for item in (value.values() if isinstance(value, dict) else value))
    return value is not None and bool(str(value).strip())


def check_written_qa(out, notes):
    text = (out / 'report.md').read_text(encoding='utf-8-sig', errors='replace')
    if not re.search(r'\d', text) and not any(line.strip() and not line.lstrip().startswith('#') for line in text.splitlines()):
        notes.append('report.md has no findings')
    decisions = (out / 'decisions.md').read_text(encoding='utf-8-sig', errors='replace')
    words = len(decisions.split())
    if words == 0 or words > 500:
        notes.append(f"decisions.md has {words} words (1-500 required)")
    if 'document the three structural defects' in decisions.casefold() and not re.search(r'\d', decisions):
        notes.append('decisions.md contains unfinished template instructions')
    try:
        pm = json.loads((out / "plan_metrics.json").read_bytes().decode("utf-8-sig"))
        if not isinstance(pm, dict) or not populated(pm):
            notes.append("plan_metrics.json needs a populated object, not an empty template")
        json.dumps(pm, allow_nan=False)
    except Exception as exc:
        notes.append(f"plan_metrics.json is not JSON: {exc}")
    return check(not notes, notes)


def view_reference(grid, center, destination):
    column, row, depth = np.rint((np.array(center) - [grid.x0, grid.y0, grid.z[0]]) / GRID_MM).astype(int)
    views = (grid.hu[depth], grid.hu[:, :, column], grid.hu[:, row, :])
    panel = np.vstack(views)
    image = Image.fromarray((np.clip((panel + 200) / 600, 0, 1) * 255).astype('uint8'))
    image.resize((3 * image.width, 3 * image.height)).save(destination)


def qa_evidence(out, checks):
    return {
        'verified': {
            'beams': checks['beams'], 'segments_by_angle': checks['segments']['segments_per_beam'],
            'verified_csv_values': checks['dvh_csv']['declared'], 'nominal_pass': checks['dvh_csv']['statuses'],
            'limits': {key: spec[3:] for key, spec in {**CONSTRAINTS, **NORMS}.items()},
            'recomputed': checks['constraints']['values'], 'rtdose': checks['constraints']['values_from_rtdose'],
        },
        'submission': {name: (out / name).read_text(encoding='utf-8-sig', errors='replace')
                       for name in ('report.md', 'decisions.md', 'plan_metrics.json')},
    }


# ------------------------------------------------------------------------------------- RTPLAN
def fixed_geometry(beam):
    first = beam.ControlPointSequence[0]
    fields = ("NominalBeamEnergy", "GantryAngle", "BeamLimitingDeviceAngle", "PatientSupportAngle", "IsocenterPosition")
    for field in fields:
        if getattr(first, field, None) is None:
            raise Reject(f"beam {beam.BeamNumber}, first control point: missing {field}")
    gantry = float(first.GantryAngle) % 360
    iso = np.asarray(first.IsocenterPosition, float)
    if str(getattr(beam, "RadiationType", "PHOTON")).upper() != "PHOTON":
        raise Reject(f"beam {beam.BeamNumber}: expected PHOTON")
    for index, point in enumerate(beam.ControlPointSequence):
        where = f"beam {beam.BeamNumber}, control point {index}"
        for field, expected in (("GantryAngle", gantry), ("PatientSupportAngle", 0), ("BeamLimitingDeviceAngle", 0)):
            angle = float(getattr(point, field, expected))
            if not abs((angle - expected + 180) % 360 - 180) <= 0.01:
                raise Reject(f"{where}: {field} must stay at {expected} degrees")
        for field in ("GantryRotationDirection", "PatientSupportRotationDirection", "BeamLimitingDeviceRotationDirection"):
            if getattr(point, field, "NONE") not in (None, "", "NONE"):
                raise Reject(f"{where}: {field} specifies rotation for a fixed field")
        if not abs(float(getattr(point, "NominalBeamEnergy", first.NominalBeamEnergy)) - 6) <= 0.01:
            raise Reject(f"{where}: NominalBeamEnergy must be 6 MV")
        position = np.asarray(getattr(point, "IsocenterPosition", iso), float)
        if position.shape != (3,) or not np.all(np.abs(position - iso) <= 0.01):
            raise Reject(f"{where}: invalid or changing IsocenterPosition")
    return gantry if gantry < 359.5 else gantry - 360, iso


def read_plan(ds) -> dict:
    """Beams with gantry angle, energy, isocenter, meterset and MLC segments (raises if malformed)."""
    if len(ds.FractionGroupSequence) != 1:
        raise Reject("expected one fraction group for the replayed course")
    group = ds.FractionGroupSequence[0]
    if getattr(group, "NumberOfFractionsPlanned", None) != NFX:
        raise Reject(f"NumberOfFractionsPlanned must match the prescription and replay ({NFX})")
    mu = {}
    for rb in group.ReferencedBeamSequence:
        if int(rb.ReferencedBeamNumber) in mu:
            raise Reject(f"duplicate beam reference {rb.ReferencedBeamNumber}")
        mu[int(rb.ReferencedBeamNumber)] = float(rb.BeamMeterset) if getattr(rb, "BeamMeterset", None) not in (None, "") else None
    if sorted(mu) != sorted(int(beam.BeamNumber) for beam in ds.BeamSequence) or getattr(group, "NumberOfBeams", len(mu)) != len(mu):
        raise Reject("fraction group must reference each delivered beam once")
    beams = []
    for b in ds.BeamSequence:
        cps = b.ControlPointSequence
        if not cps:
            raise Reject(f"beam {b.BeamNumber}: no control points")
        cp0 = cps[0]
        gantry, iso = fixed_geometry(b)
        if (getattr(b, 'NumberOfControlPoints', len(cps)) != len(cps)
                or any(getattr(point, 'ControlPointIndex', index) != index for index, point in enumerate(cps))):
            raise Reject(f"beam {b.BeamNumber}: inconsistent control point count or indices")
        devices = {}
        for d in getattr(b, "BeamLimitingDeviceSequence", []) or []:
            t = str(d.RTBeamLimitingDeviceType).upper()
            if t in ("MLCX", "MLCY"):
                if devices:
                    raise Reject(f"beam {b.BeamNumber}: multiple MLC devices")
                devices[t] = np.asarray([float(v) for v in d.LeafPositionBoundaries], float)
        pos, states = {}, []
        for cp in cps:
            for p in getattr(cp, "BeamLimitingDevicePositionSequence", []) or []:
                pos[str(p.RTBeamLimitingDeviceType).upper()] = np.asarray([float(v) for v in p.LeafJawPositions], float)
            states.append((float(cp.CumulativeMetersetWeight), dict(pos)))
        final = float(getattr(b, "FinalCumulativeMetersetWeight", states[-1][0]))
        cumulative = np.array([weight for weight, _ in states])
        if (not np.isfinite(cumulative).all() or cumulative[0] != 0 or np.any(np.diff(cumulative) < 0)
                or final <= 0 or not math.isclose(cumulative[-1], final, rel_tol=1e-5)):
            raise Reject(f"beam {b.BeamNumber}: cumulative meterset must increase from zero to the final weight")
        beams.append({
            "number": int(b.BeamNumber),
            "gantry": gantry,
            "energy": float(cp0.NominalBeamEnergy),
            "iso": iso,
            "meterset": mu.get(int(b.BeamNumber)),
            "final": final,
            "devices": devices,
            "states": states,
        })
    return {"beams": beams, "nfx": int(group.NumberOfFractionsPlanned)}


def _overlap(a0, a1, b0, b1):
    return np.clip(np.minimum(a1, b1) - np.maximum(a0, b0), 0, None)


def rectangles(beam, state):
    kind, bounds = next(iter(beam["devices"].items()))
    leaves = state.get(kind)
    if (len(bounds) < 2 or not np.isfinite(bounds).all() or np.any(np.diff(bounds) <= 0)
            or leaves is None or len(leaves) != 2 * (len(bounds) - 1) or not np.isfinite(leaves).all()):
        raise Reject(f"beam {beam['number']}: invalid {kind} boundaries or leaf positions")
    rows = np.stack([bounds[:-1], bounds[1:]])
    travel = leaves.reshape(2, -1)
    if np.any(travel[0] > travel[1]):
        raise Reject(f"beam {beam['number']}: crossed opposing {kind} leaves")
    windows = np.stack([travel, rows] if kind == 'MLCX' else [rows, travel])
    for axis, label in enumerate(('X', 'Y')):
        for jaw in (label, 'ASYM' + label):
            if jaw in state:
                limits = state[jaw]
                if len(limits) != 2 or not np.isfinite(limits).all() or limits[1] < limits[0]:
                    raise Reject(f"beam {beam['number']}: invalid {jaw} jaws")
                windows[axis] = np.clip(windows[axis], *limits)
    return windows[:, :, (windows[:, 1] > windows[:, 0]).all(axis=0)]


# How the leaves between two control points are read (DICOM PS3.3 C.8.8.14.5 leaves it open):
# "pairs": equal openings at both ends of a delivering interval;
# "start": each control point's leaves hold until the next one, as matRad c014dc82 writes
# (matRad_exportDicomRTPlan.m: one control point per shape at the weight before it, plus a final
# one) and reads back (matRad_importFieldShapes.m); "end": each control point's leaves cover the
# interval that ends at it (one control point per shape at the weight after it).
READINGS = ("pairs", "start", "end")


def beam_maps(beam, centers):
    openings = [rectangles(beam, state) for _, state in beam['states']]
    extent = np.concatenate([centers.T, np.concatenate(openings, axis=2).reshape(2, -1)], axis=1)
    origin = centers[0] - BIXEL_MM * np.ceil((centers[0] - extent.min(axis=1)) / BIXEL_MM)
    size = 1 + np.ceil((extent.max(axis=1) - origin) / BIXEL_MM)
    if np.any(size > 512):
        raise Reject(f"beam {beam['number']}: aperture extent incompatible with phantom")
    indices = (centers - origin) / BIXEL_MM
    cells = np.rint(indices).astype(int)
    if np.max(abs(indices - cells)) > 1e-5 or len(np.unique(cells, axis=0)) != len(cells):
        raise Reject(f"beam {beam['number']}: rays must occupy distinct cells of a 5 mm grid")
    axes = [start + BIXEL_MM * np.arange(length)[:, None] for start, length in zip(origin, size)]
    start_map, end_map = np.zeros((2, *size.astype(int)))
    intervals = np.diff([weight for weight, _ in beam['states']]) * (beam['meterset'] / beam['final'])
    paired = True
    for index, aperture in enumerate(openings):
        spans = [_overlap(axis - BIXEL_MM / 2, axis + BIXEL_MM / 2, *limits) / BIXEL_MM
                 for axis, limits in zip(axes, aperture)]
        fraction = spans[0] @ spans[1].T
        if index < len(intervals):
            start_map += intervals[index] * fraction
        if index and intervals[index - 1] > 0:
            end_map += intervals[index - 1] * fraction
            paired &= np.array_equal(openings[index - 1], aperture)
    maps = {'start': start_map, 'end': end_map}
    if paired:
        maps['pairs'] = start_map
    return tuple(cells.T), maps


def common_scale(samples):
    """Bisect the convex worst relative error using the active beam's individual optimum."""
    terms = []
    for target, delivered, outside in samples:
        norm = float(np.linalg.norm(target))
        power = float(delivered @ delivered + outside ** 2)
        if norm == 0 or power == 0:
            return None
        optimum = float(target @ delivered) / power
        residual = math.hypot(np.linalg.norm(target - optimum * delivered), optimum * outside) / norm
        terms.append((optimum, residual, math.sqrt(power) / norm, outside / norm))
    optima, residuals, slopes, leakage = np.asarray(terms).T
    lower, upper = optima.min(), optima.max()
    for _ in range(60):
        scale = (lower + upper) / 2
        errors = np.hypot(residuals, slopes * (scale - optima))
        if scale < optima[np.argmax(errors)]:
            lower = scale
        else:
            upper = scale
    return scale, errors, leakage * scale


def segment_counts(plan: dict) -> dict:
    """Segments per beam (by gantry angle): control-point intervals that deliver meterset."""
    return {round(b["gantry"], 1): sum(1 for (c0, _), (c1, _) in zip(b["states"][:-1], b["states"][1:]) if c1 > c0)
            for b in plan["beams"]}


def check_plan_fluence(plan: dict, rep: dict) -> dict:
    beams = plan["beams"]
    if plan['nfx'] != rep['nfx']:
        return check(False, ['fraction count differs between RTPLAN and replay'])
    if any(b["meterset"] is None or not math.isfinite(b["meterset"]) or b["meterset"] <= 0 for b in beams):
        return check(False, ["every beam needs a positive BeamMeterset"])
    if any(not b["devices"] for b in beams):
        return check(False, ["a beam has no MLCX/MLCY leaf position boundaries"])
    w, rays, nr, ga = rep["w"], rep["rays"], rep["nr"], rep["angles"]
    offsets = np.concatenate([[0], np.cumsum(nr)])
    order = []
    for i, a in enumerate(ga):
        match = [b for b in beams if abs((b["gantry"] - a + 180) % 360 - 180) <= 0.5]
        if len(match) != 1:
            return check(False, [f"no single RTPLAN beam at the replay's gantry angle {a}"])
        order.append(match[0])
    best = None
    for signs in itertools.product((1, -1), repeat=2):
        samples = {reading: [] for reading in READINGS}
        for index, beam in enumerate(order):
            block = slice(offsets[index], offsets[index + 1])
            cells, maps = beam_maps(beam, rays[block][:, [0, 2]] * signs)
            for reading, delivered in maps.items():
                outside = delivered.copy()
                outside[cells] = 0
                samples[reading].append((w[block], delivered[cells], float(np.linalg.norm(outside))))
        for reading in READINGS:
            if len(samples[reading]) != len(order):
                continue
            fit = common_scale(samples[reading])
            if fit is None:
                continue
            scale, errors, leakage = fit
            worst = float(max(errors))
            if best is None or worst < best[0]:
                best = (worst, reading, signs, scale, errors, leakage)
    if best is None:
        return check(False, ['each beam needs nonzero replay and delivered fluence'])
    worst, reading, signs, scale, errors, leakage = best
    ok = worst <= PLAN_FLUENCE_MAX_REL_ERR + 1e-12 and scale > 0
    return check(ok, [] if ok else [f"worst beam relative L2 error {worst:.6f} including off-ray fluence"],
                 rel_error=worst, reading=reading, scale_w_per_meterset=scale, leaf_axes_sign=signs,
                 per_beam=[dict(gantry=float(angle), rel_error=float(err), off_ray_rel_error=float(off))
                           for angle, err, off in zip(ga, errors, leakage)])


def check_segments(plan: dict) -> dict:
    counts = segment_counts(plan)
    over = {a: n for a, n in counts.items() if n > MAX_SEGMENTS_PER_BEAM}
    return check(not over, [f"more than {MAX_SEGMENTS_PER_BEAM} segments in beam(s) at gantry {over}"] if over else [],
                 segments_per_beam=counts, limit_per_beam=MAX_SEGMENTS_PER_BEAM)


# ------------------------------------------------------------------------------------- replay
REPLAY_VARS = ("w_replay", "dij_physicalDose", "dij_dimensions", "nFractions", "stf_gantryAngles",
               "stf_numOfRays", "stf_rayPos_bev")


def read_replay(path: Path, grid: Grid) -> dict:
    """The replay contract's variables (raises Reject when one is missing or inconsistent)."""
    try:
        info = {name: (shape, cls) for name, shape, cls in sio.whosmat(str(path))}
    except NotImplementedError:
        raise Reject("replay_state.mat is MATLAB -v7.3 (HDF5); the contract asks for -v7")
    except Exception as exc:
        raise Reject(f"replay_state.mat is not a MATLAB v5/v7 file: {exc}")
    missing = [v for v in REPLAY_VARS if v not in info]
    if missing:
        raise Reject(f"replay_state.mat lacks {missing}")
    small = sio.loadmat(str(path), variable_names=[v for v in REPLAY_VARS if v != "dij_physicalDose"])

    def num(name, shape=None):
        a = small[name]
        if sps.issparse(a):
            a = a.toarray()
        a = np.asarray(a)
        if a.dtype.kind not in "fiub":
            raise Reject(f"{name} is not numeric ({a.dtype})")
        a = a.astype(np.float64)
        if not np.isfinite(a).all():
            raise Reject(f"{name} has non-finite values")
        return a

    w = num("w_replay").ravel()
    dims = num("dij_dimensions").ravel()
    nfx = num("nFractions").ravel()
    angles = num("stf_gantryAngles").ravel()
    nr = num("stf_numOfRays").ravel()
    rays = num("stf_rayPos_bev")
    if list(dims) != list(grid.shape[1:]) + [grid.shape[0]]:
        raise Reject(f"dij_dimensions {dims.tolist()}, expected the 3 mm CT grid [183 183 90]")
    if nfx.size != 1 or nfx[0] != NFX:
        raise Reject(f"nFractions {nfx.tolist()}, expected {NFX}")
    if angles.size != 7 or sorted(round(a % 360, 2) for a in angles) != ANGLES:
        raise Reject(f"stf_gantryAngles {angles.tolist()}, expected the 7 template angles")
    if nr.size != 7 or np.any(nr < 1) or np.any(nr != np.round(nr)):
        raise Reject(f"stf_numOfRays {nr.tolist()} is not 7 positive integers")
    nr = nr.astype(int)
    if rays.ndim != 2 or rays.shape != (int(nr.sum()), 3) or w.size != rays.shape[0]:
        raise Reject(f"stf_rayPos_bev {rays.shape} / w_replay {w.size} / sum(stf_numOfRays) {int(nr.sum())} disagree")
    if rays.size and (np.abs(rays[:, 1]).max() > 1e-6 or np.abs(rays[:, [0, 2]]).max() > 400):
        raise Reject("stf_rayPos_bev rows must be [x 0 z] beam's-eye-view positions within 400 mm of the isocenter")
    if w.size > MAX_BIXELS:
        raise Reject(f"{w.size} bixels; more than {MAX_BIXELS} cannot come from this target")
    if np.any(w < 0):
        raise Reject("w_replay has negative weights")
    if not w.any():
        raise Reject("w_replay is all zero")
    shape, cls = info["dij_physicalDose"]
    if cls != "sparse" and int(np.prod(shape)) > 200_000_000:
        raise Reject(f"dij_physicalDose is a dense {tuple(shape)} matrix; save it sparse")
    if tuple(shape) != (int(np.prod(dims)), w.size):
        raise Reject(f"dij_physicalDose is {tuple(shape)}, expected ({int(np.prod(dims))}, {w.size})")
    return {"w": w, "dims": dims.astype(int), "nfx": NFX, "angles": angles, "nr": nr, "rays": rays}


def replayed_dose(path: Path, rep: dict, grid: Grid) -> np.ndarray:
    D = sio.loadmat(str(path), variable_names=["dij_physicalDose"])["dij_physicalDose"]
    if sps.issparse(D):
        D = D.astype(np.float64, copy=False)
    else:
        D = np.asarray(D, dtype=np.float64)
    v = D @ rep["w"]
    d = np.asarray(v).ravel().reshape(tuple(rep["dims"]), order="F") * rep["nfx"]
    return np.transpose(d, (2, 0, 1))


def compare_doses(sub: np.ndarray, ref: np.ndarray, region: np.ndarray) -> tuple[bool, dict]:
    diff = np.abs(sub - ref)[region]
    hi = region & (ref >= 0.5 * ref.max())
    scale = float(np.median(sub[hi] / ref[hi])) if hi.any() else float("nan")
    stats = {
        "max_abs_gy": round(float(diff.max()), 4),
        "p999_abs_gy": round(float(np.quantile(diff, 0.999)), 4),
        "mean_abs_gy": round(float(diff.mean()), 4),
        "median_ratio_high_dose": round(scale, 5) if math.isfinite(scale) else "nan",
        "voxels": int(region.sum()),
    }
    ok = (math.isfinite(scale) and stats["max_abs_gy"] <= DOSE_MAX_ABS and stats["p999_abs_gy"] <= DOSE_P999_ABS
          and abs(scale - 1) <= DOSE_MAX_SCALE_DEV)
    return ok, stats


def recompute_dose(work: Path, grid: Grid, rep: dict, iso: np.ndarray, body: np.ndarray, assets: Path,
                   timeout: int) -> tuple[np.ndarray, dict]:
    """Run recompute.m (the verifier's own script) on the verifier's CT import and the replay's beams."""
    cube = np.transpose(grid.hu, (1, 2, 0))  # matRad (y, x, z)
    body_yxz = np.transpose(body, (1, 2, 0))
    sio.savemat(str(work / "recompute_in.mat"), {
        "cubeHU": cube, "x": (grid.x0 + grid.dx * np.arange(grid.shape[2]))[None],
        "y": (grid.y0 + grid.dy * np.arange(grid.shape[1]))[None], "z": grid.z[None],
        "res": np.array([[grid.dx, grid.dy, grid.dz]]),
        "body_idx": (np.flatnonzero(body_yxz.ravel(order="F")) + 1).astype(np.float64)[:, None],
        "iso": iso[None].astype(np.float64), "gantry": rep["angles"][None], "nr": rep["nr"][None].astype(np.float64),
        "rays": rep["rays"], "w": rep["w"][:, None], "nfx": float(rep["nfx"]), "bixelWidth": BIXEL_MM,
    }, do_compression=True)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TMPDIR")}
    env.update(OCTAVE_HOME="/opt/rtplan-matrad", QT_QPA_PLATFORM="offscreen", OMP_NUM_THREADS="4",
               OPENBLAS_NUM_THREADS="4", HOME=str(work), PATH="/opt/rtplan-matrad/bin:/usr/bin:/bin")
    here = Path(__file__).resolve().parent
    cmd = ["/opt/rtplan-matrad/bin/octave", "--no-gui", "--no-window-system", "--norc", "--path",
           "/opt/matrad-c014dc82", "--eval",
           f"addpath('{here}'); recompute('{work}', '{(assets / 'input/machine/benchmark_6MV.mat').resolve()}')"]
    t0 = time.time()
    product = work / "recompute_out.mat"
    product.unlink(missing_ok=True)
    proc = subprocess.run(cmd, cwd=str(work), env=env, capture_output=True, text=True, timeout=timeout)
    log = (proc.stdout or "")[-3000:] + (proc.stderr or "")[-3000:]
    (work / "recompute.log").write_text(log)
    if proc.returncode != 0 or not product.is_file():
        raise RuntimeError(f"matRad produced no reliable dose (exit {proc.returncode}): {log[-1500:]}")
    dose = sio.loadmat(str(product))["dose"]
    if dose.shape != cube.shape or dose.dtype.kind != "f" or not np.isfinite(dose).all():
        raise RuntimeError("Invalid matRad recomputation output")
    dose = dose.astype(np.float64, copy=False)
    return np.transpose(dose, (2, 0, 1)), {"seconds": round(time.time() - t0, 1)}


# ------------------------------------------------------------------------------------- main
def score(out: Path, assets: Path, work: Path, recompute_timeout: int) -> dict:
    checks: dict[str, dict] = {}
    result = {"checks": checks}

    def done():
        result["reward"] = 1.0 if checks and all(c["ok"] for c in checks.values()) and len(checks) == len(CHECKS) else 0.0
        result["failed"] = [k for k in CHECKS if k not in checks or not checks[k]["ok"]]
        return result

    # files: regular, non-empty, never through a link
    bad = []
    for rel in REQUIRED:
        p = out / rel
        try:
            st = os.lstat(p)
        except OSError:
            bad.append(f"missing: {rel}")
            continue
        if not stat.S_ISREG(st.st_mode):
            bad.append(f"not a regular file: {rel}")
        elif st.st_size == 0:
            bad.append(f"empty: {rel}")
    checks["files"] = check(not bad, bad)
    if bad:
        return done()

    grid = Grid(assets / "input/dicom/CT")
    in_rois = {r["name"]: r for r in read_rtstruct(pydicom.dcmread(str(assets / "input/dicom/RTSTRUCT.dcm")))}
    gold = {r["name"]: r for r in read_rtstruct(pydicom.dcmread(str(assets / "RTSTRUCT_gold.dcm")))}
    body_original = rasterize(gold["BODY"]["contours"], grid)[0]
    external = recipe_external(grid)
    region = ndi.binary_erosion(external, iterations=COMPARE_EROSION_VOXELS)
    dose_voxels = None  # the union of the submitted structures: the cst a plan from this RTSTRUCT computes in

    # dicom: parse and frame of reference
    ds = {}
    notes = []
    for name in ("RTPLAN.dcm", "RTDOSE.dcm", "RTSTRUCT_corrected.dcm"):
        try:
            ds[name] = pydicom.dcmread(str(out / name))
        except Exception as exc:
            notes.append(f"{name} does not parse: {exc}")
    if not notes:
        try:
            fors = {
                "RTPLAN": str(ds["RTPLAN.dcm"].FrameOfReferenceUID),
                "RTDOSE": str(ds["RTDOSE.dcm"].FrameOfReferenceUID),
                "RTSTRUCT": str(ds["RTSTRUCT_corrected.dcm"].ReferencedFrameOfReferenceSequence[0].FrameOfReferenceUID),
            }
            wrong = {k: v for k, v in fors.items() if v != grid.for_uid}
            if wrong:
                notes.append(f"FrameOfReferenceUID differs from the CT's {grid.for_uid}: {wrong}")
        except Exception as exc:
            notes.append(f"FrameOfReferenceUID unreadable: {exc}")
    checks["dicom"] = check(not notes, notes)
    if notes:
        return done()

    # beams (v1.1 G1)
    plan = None
    try:
        plan = read_plan(ds["RTPLAN.dcm"])
        b = plan["beams"]
        notes = []
        if len(b) != 7:
            notes.append(f"{len(b)} beams, expected 7")
        else:
            for a, e in zip(sorted(x["gantry"] for x in b), ANGLES):
                if abs(a - e) > 0.5:
                    notes.append(f"gantry angle {a} vs expected {e}")
        isos = [x["iso"] for x in b]
        if any(i is None or i.shape != (3,) or not np.isfinite(i).all() for i in isos):
            notes.append("a beam has no IsocenterPosition")
        elif max(float(np.abs(i - isos[0]).max()) for i in isos) > 0.01:
            notes.append("beams have different isocenters")
        checks["beams"] = check(not notes, notes, fractions=plan['nfx'],
                                meterset_by_angle={beam['gantry']: beam['meterset'] for beam in b},
                                isocenter=None if notes else isos[0].tolist())
    except Reject as exc:
        checks["beams"] = check(False, [str(exc)])
    except Exception as exc:
        checks["beams"] = check(False, [f"RTPLAN unreadable: {type(exc).__name__}: {exc}"])

    # rtdose_grid
    dose = covered = None
    try:
        dose, covered, note = load_rtdose_on_grid(ds["RTDOSE.dcm"], grid)
        notes = [note] if note else []
        if not covered[region].all():
            checks["rtdose_grid"] = check(False, notes + ["RTDOSE does not cover the body (the External more than 9 mm in)"])
            dose = None
        else:
            checks["rtdose_grid"] = check(True, notes, max_dose_gy=round(float(dose.max()), 3))
    except Reject as exc:
        checks["rtdose_grid"] = check(False, [str(exc)])
    except Exception as exc:
        checks["rtdose_grid"] = check(False, [f"RTDOSE unreadable: {type(exc).__name__}: {exc}"])

    # structures
    masks = {}
    try:
        sub_rois = read_rtstruct(ds["RTSTRUCT_corrected.dcm"])
    except Exception as exc:
        sub_rois = None
        checks["structures"] = check(False, [f"RTSTRUCT unreadable: {type(exc).__name__}: {exc}"])
    if sub_rois is not None:
        notes, info = [], {}
        for r in sub_rois:
            m, off = rasterize(r["contours"], grid)
            r["mask"], r["off_plane"] = m, off
        by_key = index_rois(sub_rois, notes)
        ctv = rasterize(in_rois["PTV_placeholder"]["contours"], grid)[0]
        ptv_ref = recipe_ptv(ctv, grid)
        ptv = by_key.get("PTV_7800")
        if ptv is None or not ptv['mask'].any():
            notes.append("no PTV (PTV_7800 or an alias) with contours")
        else:
            center = np.argwhere(ptv['mask']).mean(axis=0)[::-1] * GRID_MM + [grid.x0, grid.y0, grid.z[0]]
            geometry = checks['beams']
            geometry['ptv_centroid'] = center.tolist()
            if geometry['ok'] and np.max(np.abs(center - geometry['isocenter'])) > GRID_MM:
                geometry['ok'] = False
                geometry['notes'].append('IsocenterPosition more than one CT voxel from the PTV centroid')
            d = dice(ptv["mask"], ptv_ref)
            info["ptv"] = {"name": ptv["name"], "dice_vs_recipe": round(d, 4), "voxels": int(ptv["mask"].sum()),
                           "recipe_voxels": int(ptv_ref.sum())}
            if d < PTV_DICE_MIN:
                notes.append(f"PTV {ptv['name']!r} Dice {d:.3f} with the margin recipe applied to the CTV (< {PTV_DICE_MIN})")
            notes += ptv_shape_notes(ptv["mask"], ctv, ptv_ref, grid, info["ptv"])
        ext = by_key.get("External")
        if ext is None:
            notes.append("no External (External or BODY) with contours")
        else:
            cov, precision = body_extent(ext['mask'], body_original, external)
            info["external"] = {"name": ext["name"], "type": ext["type"], "body_coverage": round(cov, 4),
                                "inside_recipe": round(precision, 4)}
            if ext["type"] != "EXTERNAL":
                notes.append(f"External {ext['name']!r} has type {ext['type']!r}, expected EXTERNAL")
            if cov < EXTERNAL_COVERAGE_MIN:
                notes.append(f"External covers {100 * cov:.1f}% of the body (< 95%)")
            if precision < EXTERNAL_COVERAGE_MIN:
                notes.append(f"only {100 * precision:.1f}% of External is inside the CT body recipe (< 95%)")
        for name in CARRIED_OVER:
            ref = rasterize(in_rois[name]["contours"], grid)[0]
            roi = by_key.get(canonical_roi(name) or norm(name))
            if roi is None:
                notes.append(f"input structure {name!r} is missing")
                continue
            expected_type = 'ORGAN' if name == 'Rectum' else in_rois[name]['type']
            if roi['type'] != expected_type:
                notes.append(f"{name}: expected RTROIInterpretedType {expected_type}")
            diff = int((roi['mask'] ^ ref).sum())
            if diff > UNCHANGED_MAX_DIFF * ref.sum():
                notes.append(f"input structure {name!r} was changed ({diff} of {int(ref.sum())} voxels differ)")
        for key in ("Rectum", "Bladder", "FemHead_L", "FemHead_R", "PenileBulb", "PTV_7800", "External"):
            if key in by_key and by_key[key]['mask'].any():
                masks[key] = by_key[key]["mask"]
        dose_voxels = np.zeros(grid.shape, bool)
        for r in sub_rois:
            dose_voxels |= r["mask"]
        region &= ndi.binary_erosion(dose_voxels, iterations=COMPARE_EROSION_VOXELS)
        info["dose_voxels"] = int(dose_voxels.sum())
        checks["structures"] = check(not notes, notes, **info)

    checks["qa_files"] = check_qa(out, plan)

    # replay: contract and voxelwise replay of RTDOSE
    rep = None
    try:
        rep = read_replay(out / "replay_state.mat", grid)
    except Reject as exc:
        checks["replay"] = check(False, [str(exc)])
    except Exception as exc:
        checks["replay"] = check(False, [f"replay_state.mat unreadable: {type(exc).__name__}: {exc}"])
    if rep is not None:
        if dose is None:
            checks["replay"] = check(False, ["not computed: no usable RTDOSE to compare the replayed dose with"])
        else:
            try:
                replayed = replayed_dose(out / "replay_state.mat", rep, grid)
                diff = float(np.abs(dose - replayed)[region].max()) if region.any() else float("inf")
                ok = diff <= REPLAY_MAX_ABS
                checks["replay"] = check(ok, [] if ok else [f"reshape(dij_physicalDose * w_replay) * nFractions differs from RTDOSE "
                                                            f"by up to {diff:.4f} Gy (> {REPLAY_MAX_ABS})"],
                                         max_abs_gy=round(diff, 5) if math.isfinite(diff) else "inf")
            except Exception as exc:
                checks["replay"] = check(False, [f"replay failed: {type(exc).__name__}: {exc}"])

    # rtplan_fluence and segments
    if plan is None or rep is None:
        checks["rtplan_fluence"] = check(False, ["not computed: no usable RTPLAN or replay"])
    else:
        try:
            checks["rtplan_fluence"] = check_plan_fluence(plan, rep)
        except Reject as exc:
            checks["rtplan_fluence"] = check(False, [str(exc)])
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            checks["rtplan_fluence"] = check(False, [f"RTPLAN segments unreadable: {type(exc).__name__}: {exc}"])
    checks["segments"] = check(False, ["not computed: no usable RTPLAN"]) if plan is None else check_segments(plan)

    # dose_authenticity: the verifier's own recomputation of the plan's dose
    recomputed = None
    iso = checks["beams"].get("isocenter")
    if rep is None or dose is None or iso is None or dose_voxels is None or not region.any():
        checks["dose_authenticity"] = check(False, ["not computed: needs the replay's beams, the RTPLAN isocenter and RTDOSE"])
    else:
        iso = np.asarray(iso, float)
        lo = np.array([grid.x0, grid.y0, grid.z[0]])
        hi = lo + GRID_MM * (np.array([grid.shape[2], grid.shape[1], grid.shape[0]]) - 1)
        if np.any(iso < lo) or np.any(iso > hi):
            checks["dose_authenticity"] = check(False, [f"RTPLAN isocenter {iso.tolist()} lies outside the CT"])
        else:
            try:
                recomputed, meta = recompute_dose(work, grid, rep, iso, dose_voxels, assets, recompute_timeout)
                ok, stats = compare_doses(dose, recomputed, region)
                checks["dose_authenticity"] = check(
                    ok, [] if ok else ["RTDOSE is not matRad's dose of this plan's weights and beams"], **stats, **meta)
            except Reject as exc:
                checks["dose_authenticity"] = check(False, [str(exc)])

    # constraints and the CSV, on the verifier's DVH of its own recomputed dose (the submitted
    # contours rasterised on the CT grid); RTDOSE's values are recorded alongside
    if recomputed is not None and masks:
        notes, computed, from_rtdose, margins = [], {}, {}, {}
        for key, (roi, kind, th, op, limit, unit) in {**CONSTRAINTS, **NORMS}.items():
            if roi not in masks:
                notes.append(f"{key}: no {roi} structure")
                computed[key] = None
                continue
            v = metric(kind, masks[roi], recomputed, th)
            computed[key] = round(v, 4)
            margins[key] = round((v - limit if op == '>=' else limit - v) + CONSTRAINT_TOL, 6)
            from_rtdose[key] = round(metric(kind, masks[roi], dose, th), 4)
            if not passes(v, op, limit, CONSTRAINT_TOL):
                notes.append(f"{key} = {v:.2f} {unit} (limit {op} {limit} {unit}, tolerance {CONSTRAINT_TOL})")
        checks["constraints"] = check(not notes, notes, values=computed, values_from_rtdose=from_rtdose,
                                      margin_to_acceptance=margins)
        checks["dvh_csv"] = check_csv(out / "dvh_metrics.csv", computed)
    else:
        why = "not computed: needs the verifier's recomputation of the plan and the submitted structures"
        checks["constraints"] = check(False, [why])
        checks["dvh_csv"] = check(False, [why])
    return done()


CHECKS = ("files", "dicom", "beams", "rtdose_grid", "structures", "qa_files", "replay", "rtplan_fluence", "segments",
          "dose_authenticity", "constraints", "dvh_csv")


def prepare_figures(output, judge_dir):
    files, problems = {}, []
    for name in ('axial', 'sagittal', 'coronal'):
        destination = judge_dir / f'{name}.png'
        problem = reencode_for_judge(output / 'figures' / f'{name}.png', destination)
        if problem:
            problems.append(problem)
        files[name] = str(destination)
    if not problems and len({Path(name).read_bytes() for name in files.values()}) != 3:
        problems.append('duplicate isodose figures: three distinct views required')
    return files, problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=BASE / "output")
    ap.add_argument("--assets", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--result", type=Path, required=True)
    ap.add_argument("--recompute-timeout", type=int, default=2400)
    a = ap.parse_args()
    res = score(a.output, a.assets, a.work, a.recompute_timeout)
    if res["reward"] == 1.0:  # the figures for verify.py's Judge, which runs only after every check passed
        judge_dir = a.work / "judge"
        judge_dir.mkdir(exist_ok=True)
        files, problems = prepare_figures(a.output, judge_dir)
        if problems:
            res["checks"]["qa_files"] = check(False, problems)
            res["reward"], res["failed"] = 0.0, ["qa_files"]
        else:
            files['reference'] = str(judge_dir / 'reference.png')
            view_reference(Grid(a.assets / 'input/dicom/CT'), res['checks']['beams']['isocenter'], files['reference'])
            res["judge_files"] = files
            res['qa_evidence'] = qa_evidence(a.output, res['checks'])
    a.result.write_text(json.dumps(res, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
