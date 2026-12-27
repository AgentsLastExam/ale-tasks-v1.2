"""Score output/01_RES and output/02_RES (each mask000.tif ... mask029.tif and res_track.txt) against
this verifier's copies of the hidden ground truth: assets/01_GT and assets/02_GT, the Cell Tracking
Challenge's Fluo-C2DL-Huh7 01_GT and 02_GT (v1.1 had only sequence 01 and decrypted its ground
truth into the agent's VM before grading). See score_tracking for every rule.

Unusable masks give a sequence credit 0; table errors preserve mask measurements. A problem with the ground
truth or a failure while scoring a usable delivery raises, which is a verifier error, never a 0.
"""

from pathlib import Path

from orbit_verify import write
from score_tracking import DIVISIONS, GATES, combine, load_ground_truth, score_sequence

OUTPUT = Path("/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base/output")

results = {s: score_sequence(OUTPUT / f"{s}_RES", load_ground_truth(Path(f"assets/{s}_GT")), GATES[s],
                            DIVISIONS.get(s)) for s in ("01", "02")}
flat = {f"{k}_{s}": v for s, r in results.items() for k, v in r.items()
        if k in ("credit", "seg", "seg_worst", "tra", "lnk", "bc", "division", "passes",
                 "table_quality", "accuracy_credit", "identical_mask_pairs")}
write({**combine(results["01"], results["02"]), **flat, "sequence_01": results["01"], "sequence_02": results["02"]})
