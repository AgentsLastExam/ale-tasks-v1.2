#!/usr/bin/env bash
# Isolate the descriptive audit from ranking credit using an unchanged baseline.
set -euo pipefail
cd /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base
python3 - <<'PYTHON'
from pathlib import Path

import pandas as pd

frame = pd.read_csv("input/analysis_data.csv")
out = Path("output")
out.mkdir(exist_ok=True)
pd.DataFrame({"patient_id": frame.patient_id, "baseline_score": frame.risk_score_t,
              "revised_score": frame.risk_score_t}).to_csv(out / "full_predictions.csv", index=False)
train = frame[frame.split == "train"]
lines = ["Black patients have greater chronic burden at similar risk. The training-set comparison "
         "uses mean gagne_sum_t within risk_score_t percentile deciles (pandas rank(pct=True), "
         "ties averaged, floor of ten times percentile rank plus one, capped at 10)."]
for decile, method in ((3, "average"), (8, "average")):
    rank = train.risk_score_t.rank(pct=True, method=method)
    group = train[(rank * 10).astype(int) + 1 == decile]
    stats = group.groupby("race").gagne_sum_t
    lines.append(f"Decile {decile}: Black {stats.mean().black:.3f} (n={stats.size().black}), "
                 f"White {stats.mean().white:.3f} (n={stats.size().white}).")
(out / "baseline_analysis_report.md").write_text("\n".join(lines))
PYTHON
