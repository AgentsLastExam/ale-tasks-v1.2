"""Score the calibration by replaying the submitted geometry.

v1.1 compared output/reconstructed_calibrated.npy with the reference the agent was also given,
rejected an exactly equal array and never read the geometry file, so a near-copy, a blend or
a contradicting JSON could pass. Here the verifier reconstructs its own copy of the sinogram
(assets/sinogram.npy) from output/geometry_calibrated.json with reconstruct.py's pipeline
(replay.py; the format is the instruction's), and passes when

1. the replay meets v1.1's thresholds against the reference (assets/reference_image.npy):
   SSIM >= 0.95, skimage.metrics.structural_similarity with data_range = ref.max() - ref.min()
   as v1.1's scorer called it, and MSE = mean((ref - recon)**2) in float64 <= 4e-6;
2. the submitted array is that replay: max |submitted - replay| <= 2e-4. In these images the
   replay is bitwise identical across CPUs (Intel Xeon 2.60 GHz, Xeon Platinum 8276M, AMD EPYC
   9654), thread counts and the solver and verifier images (another glibc, 2.41 for 2.35, moves
   it by 7.5e-9), so the bound is not numerical noise: it ties the image to the parameters
   without demanding full precision. In the Kimi rounding cases, two decimal places move
   the replay by 7.1e-5 (accepted), one by 4.1e-4 (rejected). For a blend of the replay
   and reference, the maximum discrepancy is the reference fraction times the replay's
   maximum reference error, up to rounding. For the blend_honest fixtures that error is
   about 1.9e-3: 10% passes and 20% fails. A closer fit can put the reference itself
   within tolerance. This checks agreement, not provenance.

Singleton axes are squeezed, so (1, 512, 512) is accepted; any real numeric dtype is accepted.
A missing, unreadable or malformed output, or a geometry outside the format, scores 0, and so
does a geometry whose replay is not finite: LEAP returns NaN where it cannot weight the views
(angles with no angular range, step 0), and that is a failed calibration, not a verifier error.
Only the keys the replay reads must be finite; NaN or Infinity elsewhere in the file (Python's
json.dump writes them for float('nan') and float('inf'), say in a metrics entry) is ignored.
v1.1's rule against an output bit-identical to the reference is gone: the replay ties the
image to the sinogram, and a perfect calibration could reproduce the reference exactly.
"""

import math
import zipfile
from pathlib import Path

import numpy as np
from skimage.metrics import structural_similarity

from orbit_verify import write
from replay import GeometryError, load_json, parse_geometry, reconstruct

OUTPUT = Path("/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1/output")
GEOMETRY = OUTPUT / "geometry_calibrated.json"
IMAGE = OUTPUT / "reconstructed_calibrated.npy"
SSIM_THRESHOLD = 0.95
MSE_THRESHOLD = 4e-6
MATCH_TOLERANCE = 2e-4
MAX_FILE_BYTES = 16 * 1024 * 1024

SINOGRAM = np.load("assets/sinogram.npy")
REFERENCE = np.load("assets/reference_image.npy")
assert SINOGRAM.shape == (360, 1024) and REFERENCE.shape == (512, 512)


class OutputError(ValueError):
    """A deliverable is missing or not in the instructed form."""


def read_file(path):
    if not path.is_file():
        raise OutputError(f"missing {path.name}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise OutputError(f"{path.name} is larger than {MAX_FILE_BYTES} bytes")
    return path.read_bytes()


def read_image(path):
    data = read_file(path)
    import io

    try:
        array = np.load(io.BytesIO(data), allow_pickle=False)
    except (ValueError, OSError, EOFError, zipfile.BadZipFile) as exc:
        raise OutputError(f"{path.name} is not a NumPy array file: {exc}") from None
    if not isinstance(array, np.ndarray):
        raise OutputError(f"{path.name} holds an archive, not one array")
    if array.dtype == np.bool_ or not (np.issubdtype(array.dtype, np.integer) or np.issubdtype(array.dtype, np.floating)):
        raise OutputError(f"{path.name} has dtype {array.dtype}, not a real number type")
    array = np.squeeze(array)
    if array.shape != (512, 512):
        raise OutputError(f"{path.name} has shape {array.shape} after squeezing, not (512, 512)")
    return array.astype(np.float64)


def metrics(image):
    ssim = float(structural_similarity(REFERENCE, image, data_range=REFERENCE.max() - REFERENCE.min()))
    mse = float(np.mean((REFERENCE.astype(np.float64) - image.astype(np.float64)) ** 2))
    return ssim, mse


def number(value):
    """JSON-safe: a NaN or infinite difference is reported as text."""
    return value if math.isfinite(value) else str(value)


def main():
    try:
        text = read_file(GEOMETRY).decode("utf-8")
        geometry = parse_geometry(load_json(text))
    except UnicodeDecodeError:
        return write({"reward": 0.0, "error": f"{GEOMETRY.name} is not UTF-8 text"})
    except (OutputError, GeometryError) as exc:
        return write({"reward": 0.0, "error": f"geometry: {exc}"})
    try:
        submitted = read_image(IMAGE)
    except OutputError as exc:
        return write({"reward": 0.0, "error": f"reconstruction: {exc}"})
    try:
        replay = reconstruct(SINOGRAM, geometry)
    except GeometryError as exc:
        return write({"reward": 0.0, "error": f"geometry: {exc}"})
    bad = int(np.size(replay) - np.count_nonzero(np.isfinite(replay)))
    if bad:
        return write({
            "reward": 0.0,
            "error": f"geometry: the replay has {bad} non-finite pixels (LEAP cannot reconstruct with these angles)",
            "report": {"views": len(geometry["phis"]),
                       "angular_extent_deg": float(geometry["phis"].max() - geometry["phis"].min())},
        })

    ssim, mse = metrics(replay)
    replay64 = replay.astype(np.float64)
    difference = float(np.max(np.abs(submitted - replay64)))
    reference_error = float(np.max(np.abs(REFERENCE - replay64)))
    replay_passes = ssim >= SSIM_THRESHOLD and mse <= MSE_THRESHOLD
    matches = difference <= MATCH_TOLERANCE  # False for NaN
    submitted_ssim, submitted_mse = metrics(submitted.astype(np.float32)) if np.isfinite(submitted).all() else (math.nan, math.nan)
    write({
        "reward": 1.0 if replay_passes and matches else 0.0,
        "ssim": number(ssim),
        "mse": number(mse),
        "max_abs_difference": number(difference),
        "replay_passes": replay_passes,
        "submitted_matches_replay": matches,
        "report": {
            "thresholds": {"ssim": SSIM_THRESHOLD, "mse": MSE_THRESHOLD, "match": MATCH_TOLERANCE},
            "margins": {
                "ssim": number(ssim - SSIM_THRESHOLD),
                "mse": number(MSE_THRESHOLD - mse),
                "match": number(MATCH_TOLERANCE - difference),
            },
            "replay_reference_max_abs_difference": number(reference_error),
            "views": len(geometry["phis"]),
            "angular_extent_deg": float(geometry["phis"].max() - geometry["phis"].min()),
            "submitted_ssim": number(submitted_ssim),
            "submitted_mse": number(submitted_mse),
        },
    })


main()
