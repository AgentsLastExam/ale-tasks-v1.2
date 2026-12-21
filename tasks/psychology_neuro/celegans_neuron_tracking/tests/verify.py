"""Score output/137.h5: v1.1's contract (contract.py) against the verifier's own copy of the
repacked input, then evaluate.py against the published annotation (assets/gt/137_gt.h5),
with the seed frames left out. A file that breaks the contract scores 0.
"""

from pathlib import Path

import h5py
import numpy as np

from orbit_verify import write
import contract
from evaluate import load_points, score

OUTPUT = Path("/media/user/data/agenthle/psychology_neuro/celegans_neuron_tracking/137/output/137.h5")
SOURCE = Path("assets/137.h5")
GT = Path("assets/gt/137_gt.h5")

if not OUTPUT.is_file():
    write({"reward": 0.0, "error": "missing output/137.h5"})
else:
    try:
        errors = contract.check(SOURCE, OUTPUT)
    except OSError as exc:
        errors = [f"unreadable: {exc}"]
    if errors:
        write({"reward": 0.0, "contract_errors": errors})
    else:
        with h5py.File(SOURCE, "r") as f:
            seeds = [int(s) for s in f.attrs["seed_frames"]]
        pred, _ = load_points(str(OUTPUT), "points")
        gt, scale = load_points(str(GT), "points_full")
        b = score(pred, gt, scale, seeds)
        write({"reward": b.final, "raw_score": b.final,
               "S_L1": b.s_L1, "S_P3": b.s_P3, "S_NN": b.s_NN,
               "stats": {k: (v if not isinstance(v, float) or np.isfinite(v) else repr(v))
                         for k, v in b.stats.items()}})
