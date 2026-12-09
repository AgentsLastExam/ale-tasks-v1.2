"""Score output/reconstruction.npy with v1.1's scorer (score_outputs.py, new thresholds).

A delivery that is not a gradable image scores 0 with the reason, as in v1.1: no file, an
empty file, bytes numpy.load cannot read or that are not a single .npy array (an .npz archive,
say), and, inside the scorer, a shape other than (512, 512), a non-numeric dtype or a
non-finite pixel. Anything else that fails, an unusable reference or an exception while scoring
a valid image, is a verifier error: it propagates and no reward is written, where v1.1 scored
it 0. The reference is this verifier's own copy (assets/reference.npy); v1.1 decrypted it into
the agent's VM to grade.
"""

import io
import math
from pathlib import Path

import numpy as np
from orbit_verify import write
from score_outputs import score_reconstruction_bytes

OUTPUT = Path(
    "/media/user/data/agenthle/health_medicine/limited_angle_ct_dps_reconstruction/base/output/reconstruction.npy"
)
REFERENCE = Path("assets/reference.npy")


def finite(value):
    """JSON-safe copy: a perfect reconstruction has PSNR inf, which JSON cannot hold."""
    if isinstance(value, dict):
        return {key: finite(item) for key, item in value.items()}
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


def delivery_problem(data: bytes) -> str | None:
    """Why the delivered bytes are not a single .npy array, or None when they are."""
    if not data:
        return "empty reconstruction output"
    try:
        loaded = np.load(io.BytesIO(data))
    except Exception as exc:  # unreadable delivery, reported as v1.1's scorer reports it
        return f"numpy load failed: {exc}"
    if not isinstance(loaded, np.ndarray):
        return f"not a .npy array: numpy.load returned {type(loaded).__name__}"
    return None


reference_bytes = REFERENCE.read_bytes()
reference = np.load(io.BytesIO(reference_bytes))
if reference.shape != (512, 512) or not np.isfinite(reference).all():
    raise RuntimeError(f"unusable reference {REFERENCE}: shape {reference.shape}")

if not OUTPUT.is_file():
    write({"reward": 0.0, "error": f"missing output: {OUTPUT}"})
else:
    delivered = OUTPUT.read_bytes()
    problem = delivery_problem(delivered)
    if problem:
        write({"reward": 0.0, "error": problem})
    else:
        score, details = score_reconstruction_bytes(delivered, reference_bytes)
        write({"reward": float(score), "report": finite(details)})
