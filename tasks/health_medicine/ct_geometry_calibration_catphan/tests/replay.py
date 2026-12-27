"""Read output/geometry_calibrated.json and reconstruct the sinogram with it, as the
instruction defines: the FBP of input/reconstruct.py (LEAP 1.26 through leaptorch, flat
detector, Shepp-Logan ramp, negative values clamped to zero) with the submitted geometry.

Fixed, as in reconstruct.py: 1024 detector columns, detector row pitch 0.8 mm, centerRow 0,
a 512 x 512 x 1 volume of 0.8 mm voxels. Read from the JSON (keys are case-sensitive; only
these must be finite numbers, any other key is ignored whatever it holds, NaN and Infinity
included):
  SAD, SDD        required, mm, 0 < SAD < SDD <= 1e5
  DU              detector column pitch, mm, default 1.0
  offset          detector offset, mm, default 0: centerCol = 511.5 + offset / DU
  centerCol       LEAP's centerCol instead of offset; with both, they must agree to 1e-6
  tau             LEAP's rotation-axis offset, mm, default 0
  offsetX/offsetY LEAP's volume offsets, mm, default 0
  views           distinct sinogram row indices (0-359) to use, in the order given; default
                  all 360 rows in order
  angles          degrees: a list with one angle per used view, or an object
                  {"start": a, "step": d, "count": n} meaning float32(a + k*d), k = 0..n-1,
                  computed in float64; default reconstruct.py's angles of the rows used,
                  np.linspace(0, -360, 360, endpoint=False) in float32 (row i at -i degrees)
"""

import math

import numpy as np

NU = 1024
N_ROWS_SINOGRAM = 360
PIXEL_HEIGHT = 0.8
NX = NY = 512
VOXEL = 0.8
LIMIT_DISTANCE = 1e5
LIMIT_SHIFT = 1e4
LIMIT_ANGLE = 1e5
CENTER_AGREEMENT = 1e-6
# reconstruct.py's angles for the 360-row sinogram: row i at -i degrees
NOMINAL_ANGLES = np.linspace(0.0, -360.0, N_ROWS_SINOGRAM, endpoint=False, dtype=np.float32)


class GeometryError(ValueError):
    """The submitted geometry does not follow the instruction's format."""


def _number(obj, key, default=None, required=False):
    if key not in obj:
        if required:
            raise GeometryError(f"missing required key {key!r}")
        return default
    value = obj[key]
    # bool is an int subclass; a JSON true is not a number
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GeometryError(f"{key!r} must be a number, got {type(value).__name__}")
    try:
        value = float(value)
    except OverflowError:
        raise GeometryError(f"{key!r} is too large") from None
    if not math.isfinite(value):
        raise GeometryError(f"{key!r} is not finite")
    return value


def _integer(value, what):
    if isinstance(value, bool) or not isinstance(value, int):
        raise GeometryError(f"{what} must be an integer, got {value!r}")
    return value


def load_json(text):
    """JSON as Python's json reads it: NaN and Infinity (what json.dump writes for them) are read
    as floats, so they are refused only in the keys the replay reads (_number)."""
    import json

    try:
        return json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise GeometryError(f"not valid JSON: {exc}") from None


def parse_geometry(obj):
    """Validate the submitted object and return the replay parameters (plain Python values)."""
    if not isinstance(obj, dict):
        raise GeometryError("the geometry file must hold a JSON object")
    sad = _number(obj, "SAD", required=True)
    sdd = _number(obj, "SDD", required=True)
    if not 0.0 < sad < sdd <= LIMIT_DISTANCE:
        raise GeometryError(f"need 0 < SAD < SDD <= {LIMIT_DISTANCE:g} mm, got SAD {sad}, SDD {sdd}")
    du = _number(obj, "DU", 1.0)
    if not 0.0 < du <= 100.0:
        raise GeometryError(f"need 0 < DU <= 100 mm, got {du}")
    offset = _number(obj, "offset")
    center = _number(obj, "centerCol")
    from_offset = 0.5 * (NU - 1) + (0.0 if offset is None else offset) / du
    if center is None:
        center = from_offset
    elif offset is not None and abs(center - from_offset) > CENTER_AGREEMENT:
        raise GeometryError(
            f"centerCol {center} disagrees with offset {offset} (511.5 + offset/DU = {from_offset})")
    if abs(center) > LIMIT_DISTANCE:
        raise GeometryError(f"centerCol {center} out of range")
    shifts = {}
    for key in ("tau", "offsetX", "offsetY"):
        shifts[key] = _number(obj, key, 0.0)
        if abs(shifts[key]) > LIMIT_SHIFT:
            raise GeometryError(f"|{key}| must be <= {LIMIT_SHIFT:g} mm, got {shifts[key]}")

    views = obj.get("views")
    if views is None:
        views = list(range(N_ROWS_SINOGRAM))
        default_views = True
    else:
        default_views = False
        if not isinstance(views, list) or not 2 <= len(views) <= N_ROWS_SINOGRAM:
            raise GeometryError(f"'views' must be a list of 2 to {N_ROWS_SINOGRAM} row indices")
        views = [_integer(v, "each view index") for v in views]
        if len(set(views)) != len(views) or not all(0 <= v < N_ROWS_SINOGRAM for v in views):
            raise GeometryError(f"'views' must be distinct row indices from 0 to {N_ROWS_SINOGRAM - 1}")
    n = len(views)

    angles = obj.get("angles")
    if "angles" not in obj:
        phis = NOMINAL_ANGLES[np.asarray(views, dtype=np.int64)].astype(np.float64)
    elif isinstance(angles, list):
        if len(angles) != n:
            raise GeometryError(f"'angles' has {len(angles)} entries for {n} views")
        values = [_number({"angle": a}, "angle") for a in angles]
        phis = np.asarray(values, dtype=np.float64)
    elif isinstance(angles, dict):
        start = _number(angles, "start", required=True)
        step = _number(angles, "step", required=True)
        if "count" not in angles:
            raise GeometryError("missing 'angles.count'")
        count = _integer(angles["count"], "'angles.count'")
        if count != n:
            raise GeometryError(f"'angles.count' is {count} for {n} views")
        phis = start + step * np.arange(count, dtype=np.float64)
    else:
        raise GeometryError("'angles' must be a list of numbers or an object {start, step, count}")
    if not np.all(np.abs(phis) <= LIMIT_ANGLE):
        raise GeometryError(f"angles must lie within +-{LIMIT_ANGLE:g} degrees")
    phis = phis.astype(np.float32)
    if not np.all(np.isfinite(phis)):
        raise GeometryError("angles overflow float32")

    return {
        "SAD": sad, "SDD": sdd, "DU": du, "centerCol": center, "tau": shifts["tau"],
        "offsetX": shifts["offsetX"], "offsetY": shifts["offsetY"],
        "views": None if default_views else views, "phis": phis,
    }


def reconstruct(sinogram, geometry):
    """LEAP FBP of the sinogram rows with the parsed geometry, clamped at zero: (512, 512) float32."""
    import torch
    from leaptorch import Projector

    sino = np.asarray(sinogram, dtype=np.float32)
    if geometry["views"] is not None:
        sino = sino[np.asarray(geometry["views"], dtype=np.int64)]
    sino = np.ascontiguousarray(sino)
    n_view = sino.shape[0]
    proj = Projector(forward_project=True, use_static=False, use_gpu=False, gpu_device=None, batch_size=1)
    proj.set_fanbeam(n_view, 1, NU, PIXEL_HEIGHT, geometry["DU"], 0.0, geometry["centerCol"],
                     np.ascontiguousarray(geometry["phis"]), geometry["SAD"], geometry["SDD"], geometry["tau"])
    proj.leapct.set_flatDetector()
    proj.set_volume(NX, NY, 1, VOXEL, VOXEL, geometry["offsetX"], geometry["offsetY"], 0.0)
    if not proj.leapct.all_defined():
        raise GeometryError("LEAP rejected the geometry")
    sino_th = torch.from_numpy(sino[np.newaxis, :, np.newaxis, :])
    recon = torch.clamp(proj.fbp(sino_th).detach(), min=0.0)
    return recon.numpy()[0, 0].copy()
