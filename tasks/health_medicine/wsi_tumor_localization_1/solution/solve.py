"""Reference solution: write a point inside the larger metastatic focus.

The point is ground_truth.json's centroid of the two annotated foci (area-weighted), which lies
inside the larger one. Before writing it, the slide is opened with the staged helper module, as
the instruction suggests, and the 512 x 512 level-0 patch around the point is checked to be
mostly tissue by the helper's own tissue rule (84 % of it is), so the case also exercises
OpenSlide in the agent's sandbox.
"""

import json
import sys
from pathlib import Path

import numpy as np

BASE = Path("/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point")
X, Y = 71609.22907048992, 126550.81485414135

sys.path.insert(0, str(BASE / "input"))
from wsi_tools import WSINavigationEnvironment  # noqa: E402

env = WSINavigationEnvironment(str(BASE / "input" / "slide.tif"))
assert env.get_slide_metadata()["dimensions_level0"] == (97792, 221184)
patch = np.asarray(env.read_region(round(X) - 256, round(Y) - 256, 512, 512, level=0).convert("RGB"), dtype=float)
env.close()
gray = patch.mean(axis=2)
tissue = float(((gray < 220) & (gray > 10)).mean())
assert tissue > 0.5, f"patch at ({X}, {Y}) is {tissue:.0%} tissue"

out = BASE / "output" / "prediction.json"
out.write_text(json.dumps({"x": X, "y": Y}) + "\n", encoding="utf-8")
print(f"wrote {out}: ({X:.1f}, {Y:.1f}), patch {tissue:.0%} tissue")
