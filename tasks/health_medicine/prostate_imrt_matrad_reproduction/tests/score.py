"""Score a prostate IMRT bundle: binary, every check must pass (see CHECKS below); verify.py adds
the Judge's look at the three figures once every check here has passed.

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
  the input's in at most 0.5% of its voxels).
- qa_files: three PNGs >= 800x800 and not blank; beam_summary.csv with 7 rows whose gantry
  angle, meter set and segment count match RTPLAN's beams; report.md with a beam, a DVH and a
  constraint-compliance section (headings naming them, or v1.1's content matcher);
  decisions.md <= 500 words; plan_metrics.json a non-empty JSON object.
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
  meterset) per beam: 7-level Engel sequencing, optionally followed by DAO, which keeps the count.
- dose_authenticity: recompute.m recomputes the dose with matRad c014dc82 (SVDPB, the shipped
  machine, the 3 mm CT grid, dij sampling off) from the verifier's CT import, the RTPLAN
  isocenter and the replay's gantry angles, ray positions and w_replay, in the voxels of the
  submitted structures (the cst a plan from this RTSTRUCT computes in; matRad treats the rest of
  the CT as vacuum); RTDOSE must agree with it (DOSE_* tolerances) in the comparison region.
  The verifier never uses the agent's dij for this.
- constraints: the 10 applicable institutional limits and NORMS (the body maximum at most 107% of
  the prescription, which the instruction leaves to the planner) hold on the verifier's DVH of its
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
# Segments per beam: 7-level Engel on the reference and alternative plans, the astra and sol runs
# and the noext plan: at most 14 (11-14 per plan); Engel on the reference fluence at 10, 14 and 20
# levels: at most 15, 17 and 19; one segment per bixel: 265-327.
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
# Standard limits a planner applies unprompted: enforced like CONSTRAINTS but not stated in the
# instruction, so neither the CSV nor the report has to list them. The global hotspot limit: the
# maximum dose anywhere in the body at most 107% of the prescription.
NORMS = {"External_Dmax": ("External", "Dmax", None, "<=", round(78.0 * 1.07, 2), "Gy")}

# One alias table for RTSTRUCT ROI names and CSV structure names (the instruction's list).
ROI_ALIASES = {
    "PTV_7800": ("PTV_7800", "PTV", "PTV_68", "PTV_Prostate_7800"),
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
    declared, seen, ignored = {}, set(), 0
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
    missing = sorted(set(CONSTRAINTS) - set(declared))
    if missing:
        return check(False, [f"missing required metrics: {missing}"])
    bad = []
    for key, value in declared.items():
        if computed.get(key) is None or abs(value - computed[key]) > CSV_TOL:
            bad.append(f"{key}: CSV {value:.3f} vs verifier {computed.get(key)}")
    if ignored:
        notes.append(f"{ignored} supplemental row(s) ignored")
    return check(not bad, bad + notes, declared=declared)


# ------------------------------------------------------------------------------------- report
def report_section_coverage(text: str) -> set[str]:
    """v1.1's matcher: report topics from headings or quantitative summary sections."""
    sections: list[tuple[str, int, list[str]]] = [("", 0, [])]
    fence = ""
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if re.fullmatch(r" {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*", line):
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        heading = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if heading:
            sections.append((heading[2].casefold(), len(heading[1]), []))
        else:
            sections[-1][2].append(line)
    covered: set[str] = set()
    body = " ".join(line for _, _, lines in sections for line in lines).casefold()
    angle_body = re.sub(r"(?<=\d)\s*(?:°|degrees?\b|deg\b)", "", body)
    if (
        re.search(r"\b(?:7|seven)(?:-beam\b|\s+(?:coplanar\s+)?(?:\d+(?:\.\d+)?\s*mv\s+)?(?:imrt\s+)?(?:beams|fields)\b)", body)
        and re.search(r"\b6(?:\.0+)?\s*mv\b", body)
        and re.search(
            r"\b(?:gantry(?:\s+angles?)?(?:\s*\((?:deg(?:rees?)?|°)\))?\s*:?|(?:beams|fields)\s+at)\s*"
            r"\d+(?:\.\d+)?(?:\s*[,/]\s*\d+(?:\.\d+)?){6}\b(?!\s*[,/]\s*\d)",
            angle_body,
        )
    ):
        covered.add("beam summary")
    outcomes: set[str] = set()
    dvh_level: int | None = None
    number_pattern = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?"
    for heading, level, lines in sections:
        heading = re.sub(r"^\d+(?:\.\d+)*[.)]?\s+", "", heading)
        heading = re.sub(r"\s*\([^)]*\)\s*$", "", heading)
        heading_topics = {part.strip() for part in re.split(r"[/&]", heading)}
        if any(re.fullmatch(r"(?:(?:final|independent|quantitative)\s+)*(?:dvh|dose[- ]volume histograms?)"
                            r"(?:\s+(?:summary|results))?", topic) for topic in heading_topics):
            heading_topics.add("dvh")
        covered.update(heading_topics & {"beam summary", "dvh", "constraint compliance"})
        # Any heading that names the topic counts: "Beams", "Beam geometry", "DVH metrics",
        # "Dose-volume analysis", "Constraints", "DVH and constraint compliance".
        if re.search(r"\bbeams?\b", heading):
            covered.add("beam summary")
        if re.search(r"\bdvhs?\b|dose[- ]volume", heading):
            covered.add("dvh")
        if re.search(r"\bconstraints?\b", heading):
            covered.add("constraint compliance")
        if dvh_level is not None and level <= dvh_level:
            dvh_level = None
        if "dvh" in heading_topics:
            dvh_level = level
        if dvh_level is None:
            continue
        columns: list[str] = []
        for line in lines:
            if not line.strip().startswith("|"):
                columns = []
                continue
            cells = [cell.strip().strip("*").casefold() for cell in line.strip().strip("|").split("|")]
            if {"structure", "metric", "value"} <= set(cells) and {"pass", "status", "result"} & set(cells):
                columns = cells
                continue
            if not columns or len(cells) != len(columns):
                continue
            row = dict(zip(columns, cells))
            value = re.fullmatch("(" + number_pattern + r")\s*(%|gy)?", row["value"])
            if value is None or not math.isfinite(float(value[1])):
                continue
            if row.get("pass", row.get("status", row.get("result"))) not in {"true", "false", "pass", "fail"}:
                continue
            structures = [row["structure"]]
            if re.fullmatch(r"fem(?:oral)?[ _-]*heads?[ _-]*\(?\s*(?:l|left)\s*(?:[/&+]|and)\s*(?:r|right)\s*\)?", row["structure"]):
                structures = ["FemHead_L", "FemHead_R"]
            for structure in structures:
                try:
                    key = csv_metric_key(structure, row["metric"])
                except (ValueError, Reject):
                    continue
                if key not in CONSTRAINTS:
                    continue
                units = CONSTRAINTS[key][5].casefold()
                if (value[2] or row.get("units")) != units:
                    continue
                if "units" in row and row["units"] != units:
                    continue
                if "limit" in row:
                    limit = re.fullmatch(r"(<=|>=|≤|≥)\s*(" + number_pattern + r")\s*(%|gy)", row["limit"])
                    if limit is None or (limit[1].replace("≤", "<=").replace("≥", ">=") != CONSTRAINTS[key][3]
                                         or float(limit[2]) != CONSTRAINTS[key][4] or limit[3] != units):
                        continue
                outcomes.add(key)
    if set(CONSTRAINTS) <= outcomes:
        covered.add("constraint compliance")
    return covered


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
    header = [h.casefold() for h in rows[0]]
    col = {}
    for key, pattern in (("gantry", r"gantry"), ("mu", r"meter|monitor|\bmu\b"), ("segments", r"segment")):
        found = [i for i, h in enumerate(header) if re.search(pattern, h)]
        if len(found) != 1:
            return [f"beam_summary.csv needs one {key} column (header {rows[0]})"]
        col[key] = found[0]
    if plan is None:
        return ["beam_summary.csv cannot be compared: RTPLAN unreadable"]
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
    text = (out / "report.md").read_bytes().decode("utf-8", "replace")
    missing = [s for s in ("beam summary", "dvh", "constraint compliance") if s not in report_section_coverage(text)]
    if missing:
        notes.append(f"report.md lacks the template sections {missing}")
    words = len((out / "decisions.md").read_bytes().decode("utf-8", "replace").split())
    if words == 0 or words > 500:
        notes.append(f"decisions.md has {words} words (1-500 required)")
    try:
        pm = json.loads((out / "plan_metrics.json").read_bytes().decode("utf-8-sig"))
        if not isinstance(pm, dict) or not pm:
            notes.append("plan_metrics.json is not a non-empty JSON object")
    except Exception as exc:
        notes.append(f"plan_metrics.json is not JSON: {exc}")
    return check(not notes, notes)


# ------------------------------------------------------------------------------------- RTPLAN
def read_plan(ds) -> dict:
    """Beams with gantry angle, energy, isocenter, meterset and MLC segments (raises if malformed)."""
    mu = {}
    for rb in ds.FractionGroupSequence[0].ReferencedBeamSequence:
        mu[int(rb.ReferencedBeamNumber)] = float(rb.BeamMeterset) if getattr(rb, "BeamMeterset", None) not in (None, "") else None
    beams = []
    for b in ds.BeamSequence:
        cps = b.ControlPointSequence
        if not cps:
            raise Reject(f"beam {b.BeamNumber}: no control points")
        cp0 = cps[0]
        devices = {}
        for d in getattr(b, "BeamLimitingDeviceSequence", []) or []:
            t = str(d.RTBeamLimitingDeviceType).upper()
            if t in ("MLCX", "MLCY"):
                devices[t] = np.asarray([float(v) for v in d.LeafPositionBoundaries], float)
        pos, states = {}, []
        for cp in cps:
            for p in getattr(cp, "BeamLimitingDevicePositionSequence", []) or []:
                pos[str(p.RTBeamLimitingDeviceType).upper()] = np.asarray([float(v) for v in p.LeafJawPositions], float)
            states.append((float(cp.CumulativeMetersetWeight), dict(pos)))
        final = float(getattr(b, "FinalCumulativeMetersetWeight", None) or states[-1][0] or 1.0)
        iso = getattr(cp0, "IsocenterPosition", None)
        beams.append({
            "number": int(b.BeamNumber),
            "gantry": float(cp0.GantryAngle),
            "energy": float(cp0.NominalBeamEnergy),
            "iso": None if iso is None else np.asarray([float(v) for v in iso], float),
            "meterset": mu.get(int(b.BeamNumber)),
            "final": final,
            "devices": devices,
            "states": states,
        })
    return {"beams": beams}


def _overlap(a0, a1, b0, b1):
    return np.clip(np.minimum(a1, b1) - np.maximum(a0, b0), 0, None)


def _open_fraction(s: dict, kind: str, bounds: np.ndarray, X, Z, sx: int, sz: int, number: int) -> np.ndarray:
    """Open area fraction of each 5 mm bixel for one control point's leaves (and jaws)."""
    n = len(bounds) - 1
    travel, across = (sx * X, sz * Z) if kind == "MLCX" else (sz * Z, sx * X)
    h = BIXEL_MM / 2
    leaves = s.get(kind)
    if leaves is None or len(leaves) != 2 * n:
        raise Reject(f"beam {number}: {kind} leaf positions missing or not {2 * n} values")
    area = np.zeros(len(X))
    for k in range(n):
        area += _overlap(across - h, across + h, bounds[k], bounds[k + 1]) * \
            _overlap(travel - h, travel + h, leaves[k], leaves[n + k])
    frac = area / (BIXEL_MM * BIXEL_MM)
    for jaw, coord in (("ASYMX", sx * X), ("X", sx * X), ("ASYMY", sz * Z), ("Y", sz * Z)):
        if jaw in s and len(s[jaw]) == 2:
            frac = frac * _overlap(coord - h, coord + h, s[jaw][0], s[jaw][1]) / BIXEL_MM
    return frac


# How the leaves between two control points are read (DICOM PS3.3 C.8.8.14.5 leaves it open):
# "pairs": the average of both ends, which for step-and-shoot pairs (equal leaves) is exact;
# "start": each control point's leaves hold until the next one, as matRad c014dc82 writes
# (matRad_exportDicomRTPlan.m: one control point per shape at the weight before it, plus a final
# one) and reads back (matRad_importFieldShapes.m); "end": each control point's leaves cover the
# interval that ends at it (one control point per shape at the weight after it).
READINGS = ("pairs", "start", "end")


def beam_fluence(beam: dict, X: np.ndarray, Z: np.ndarray, sx: int, sz: int, reading: str = "pairs") -> np.ndarray:
    """Fluence (meterset units) at the bixels centred at matRad BEV (X, Z), with the leaves'
    travel axis at sx*X and the leaf-boundary axis at sz*Z (MLCX; MLCY swaps the two)."""
    kind = "MLCX" if "MLCX" in beam["devices"] else "MLCY"
    bounds = beam["devices"][kind]
    f = np.zeros(len(X))
    total = beam["meterset"]
    states = beam["states"]
    for (c0, s0), (c1, s1) in zip(states[:-1], states[1:]):
        dmu = (c1 - c0) / beam["final"] * total
        if dmu <= 0:
            continue
        frac = lambda s: _open_fraction(s, kind, bounds, X, Z, sx, sz, beam["number"])  # noqa: E731
        if reading == "pairs":
            f += 0.5 * dmu * (frac(s0) + frac(s1))
        else:
            f += dmu * frac(s0 if reading == "start" else s1)
    return f


def segment_counts(plan: dict) -> dict:
    """Segments per beam (by gantry angle): control-point intervals that deliver meterset."""
    return {round(b["gantry"], 1): sum(1 for (c0, _), (c1, _) in zip(b["states"][:-1], b["states"][1:]) if c1 > c0)
            for b in plan["beams"]}


def check_plan_fluence(plan: dict, rep: dict) -> dict:
    beams = plan["beams"]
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
    for reading in READINGS:
        for sx, sz in itertools.product((1, -1), (1, -1)):
            try:
                F = np.concatenate([beam_fluence(b, rays[offsets[i]:offsets[i + 1], 0], rays[offsets[i]:offsets[i + 1], 2],
                                                 sx, sz, reading) for i, b in enumerate(order)])
            except Reject as exc:
                return check(False, [str(exc)])
            denom = float(F @ F)
            c = float(w @ F) / denom if denom > 0 else 0.0
            err = float(np.linalg.norm(w - c * F) / np.linalg.norm(w))
            if best is None or err < best[0]:
                best = (err, reading, sx, sz, c)
    err, reading, sx, sz, c = best
    ok = err <= PLAN_FLUENCE_MAX_REL_ERR and c > 0
    return check(ok, [] if ok else [f"MLC segments x meterset do not reproduce w_replay: relative error {err:.4f}"],
                 rel_error=round(err, 6), reading=reading, scale_w_per_meterset=c, leaf_axes_sign=[sx, sz])


def check_segments(plan: dict) -> dict:
    counts = segment_counts(plan)
    over = {a: n for a, n in counts.items() if n > MAX_SEGMENTS_PER_BEAM}
    return check(not over, [f"more than {MAX_SEGMENTS_PER_BEAM} segments in beam(s) at gantry {over}"] if over else [],
                 segments_per_beam=counts)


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
    proc = subprocess.run(cmd, cwd=str(work), env=env, capture_output=True, text=True, timeout=timeout)
    log = (proc.stdout or "")[-3000:] + (proc.stderr or "")[-3000:]
    (work / "recompute.log").write_text(log)
    if proc.returncode != 0 or not (work / "recompute_out.mat").is_file():
        raise Reject(f"matRad recompute of the submitted beams failed (exit {proc.returncode}): {log[-1500:]}")
    dose = np.asarray(sio.loadmat(str(work / "recompute_out.mat"))["dose"], dtype=np.float64)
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
            for x in b:
                if abs(x["energy"] - 6.0) > 0.01:
                    notes.append(f"beam {x['number']} energy {x['energy']} MV, expected 6")
        isos = [x["iso"] for x in b]
        if any(i is None or i.shape != (3,) or not np.isfinite(i).all() for i in isos):
            notes.append("a beam has no IsocenterPosition")
        elif max(float(np.abs(i - isos[0]).max()) for i in isos) > 0.01:
            notes.append("beams have different isocenters")
        checks["beams"] = check(not notes, notes, isocenter=None if notes else [round(float(v), 3) for v in isos[0]])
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
        by_key = {}
        for r in sub_rois:
            key = canonical_roi(r["name"])
            m, off = rasterize(r["contours"], grid)
            r["mask"], r["off_plane"] = m, off
            if key and key not in by_key and m.any():
                by_key[key] = r
        rect = by_key.get("Rectum")
        if rect is None or rect["type"] != "ORGAN":
            notes.append(f"Rectum RTROIInterpretedType is {None if rect is None else rect['type']!r}, expected ORGAN")
        ctv = rasterize(in_rois["PTV_placeholder"]["contours"], grid)[0]
        ptv_ref = recipe_ptv(ctv, grid)
        ptv = by_key.get("PTV_7800")
        if ptv is None:
            notes.append("no PTV (PTV_7800 or an alias) with contours")
        else:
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
            cov = float((ext["mask"] & body_original).sum() / body_original.sum())
            info["external"] = {"name": ext["name"], "type": ext["type"], "body_coverage": round(cov, 4)}
            if ext["type"] != "EXTERNAL":
                notes.append(f"External {ext['name']!r} has type {ext['type']!r}, expected EXTERNAL")
            if cov < EXTERNAL_COVERAGE_MIN:
                notes.append(f"External covers {100 * cov:.1f}% of the body (< 95%)")
        for name in CARRIED_OVER:
            ref = rasterize(in_rois[name]["contours"], grid)[0]
            key = canonical_roi(name)
            cand = [r for r in sub_rois if norm(r["name"]) == norm(name) or (key and canonical_roi(r["name"]) == key)]
            if not cand:
                notes.append(f"input structure {name!r} is missing")
                continue
            diffs = [int((r["mask"] ^ ref).sum()) for r in cand]
            if min(diffs) > UNCHANGED_MAX_DIFF * ref.sum():
                notes.append(f"input structure {name!r} was changed ({min(diffs)} of {int(ref.sum())} voxels differ)")
        for key in ("Rectum", "Bladder", "FemHead_L", "FemHead_R", "PenileBulb", "PTV_7800", "External"):
            if key in by_key:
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
            checks["replay"] = check(False, ["no usable RTDOSE to compare the replayed dose with"])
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
    checks["segments"] = check(False, ["not computed: RTPLAN unreadable"]) if plan is None else check_segments(plan)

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
        notes, computed, from_rtdose = [], {}, {}
        for key, (roi, kind, th, op, limit, unit) in {**CONSTRAINTS, **NORMS}.items():
            if roi not in masks:
                notes.append(f"{key}: no {roi} structure")
                computed[key] = None
                continue
            v = metric(kind, masks[roi], recomputed, th)
            computed[key] = round(v, 4)
            from_rtdose[key] = round(metric(kind, masks[roi], dose, th), 4)
            if not passes(v, op, limit, CONSTRAINT_TOL):
                notes.append(f"{key} = {v:.2f} {unit} (limit {op} {limit} {unit}, tolerance {CONSTRAINT_TOL})")
        checks["constraints"] = check(not notes, notes, values=computed, values_from_rtdose=from_rtdose)
        checks["dvh_csv"] = check_csv(out / "dvh_metrics.csv", computed)
    else:
        why = "not computed: needs the verifier's recomputation of the plan and the submitted structures"
        checks["constraints"] = check(False, [why])
        checks["dvh_csv"] = check(False, [why])
    return done()


CHECKS = ("files", "dicom", "beams", "rtdose_grid", "structures", "qa_files", "replay", "rtplan_fluence", "segments",
          "dose_authenticity", "constraints", "dvh_csv")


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
        files, problems = {}, []
        for name in ("axial", "sagittal", "coronal"):
            problem = reencode_for_judge(a.output / "figures" / f"{name}.png", judge_dir / f"{name}.png")
            if problem:
                problems.append(problem)
            files[name] = str(judge_dir / f"{name}.png")
        if problems:
            res["checks"]["qa_files"] = check(False, problems)
            res["reward"], res["failed"] = 0.0, ["qa_files"]
        else:
            res["judge_files"] = files
    a.result.write_text(json.dumps(res, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
