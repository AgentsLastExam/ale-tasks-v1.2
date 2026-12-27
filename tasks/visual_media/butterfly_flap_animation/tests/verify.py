"""Score output/output.mp4 with score_video.py against the verifier's own copy of the artwork
(assets/butterfly.jpeg); v1.1 read the artwork from the agent's task folder."""

import math
from pathlib import Path

from orbit_verify import write

import score_video

OUTPUT = Path("/media/user/data/agenthle/visual_media/butterfly_flap_animation/base/output/output.mp4")
SOURCE = Path("assets/butterfly.jpeg")


def finite(value):
    """JSON-safe copy: non-finite numbers become strings, tuples lists, numpy scalars floats."""
    if isinstance(value, dict):
        return {str(k): finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    return value


res = score_video.score(OUTPUT, SOURCE)
m = res.metrics
fl, pa, art = m.get("flaps", {}), m.get("path", {}), m.get("artwork", {})
result = {
    "reward": min(1.0, max(0.0, float(res.reward))),
    "reason": res.reason,
    "gated": 1 if res.gate else 0,
    "components": res.components,
    # top-level numbers the calibration cases check
    "closures": len(fl.get("closures", [])) if fl else -1,
    "turns": len(pa.get("turns", [])) if pa else -1,
    "x_travel": pa.get("x_travel", -1.0) if pa else -1.0,
    "artwork_margin": art.get("margin", -1.0) if art else -1.0,
    "solidity": art.get("solidity", -1.0) if art else -1.0,
    "seen_fraction": m.get("seen_fraction", -1.0),
    "metrics": m,
}
write(finite(result))
