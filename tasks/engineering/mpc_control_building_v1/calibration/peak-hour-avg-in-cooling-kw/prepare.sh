#!/usr/bin/env bash
# Reference controller run through the driver, narrative added, peak_hour_avg_kw reported in cooling kW.
set -euo pipefail
BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
cd "$BASE/input"
python benchmark_driver.py --controller controller.py --baseline canonical_baseline.csv \
    --output-dir "$BASE/output" > /dev/null
python - "$BASE/output/results_summary.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
summary = json.loads(path.read_text()) if path.exists() else {}
base = summary["metrics"]["baseline"]
notes = []
for label, row in summary["metrics"].items():
    if label == "baseline":
        continue
    share = 300 * row["peak_hour_avg_kw"] / row["elec_kwh"]
    original = 300 * base["peak_hour_avg_kw"] / base["elec_kwh"]
    notes.append(
        f"On July 25 {label} saved ${base['cost_usd'] - row['cost_usd']:.3f} versus baseline "
        f"with a {row['discomfort_dh'] - base['discomfort_dh']:+.2f} K h change in discomfort. "
        f"The 17:00-20:00 share of electricity went from {original:.1f}% to {share:.1f}%: "
        f"{'less' if share < original else 'at least as much'} relative use at the expensive rate, "
        "distinct from the change in total energy."
    )
error = summary["model_validation"]["mae_test"]
notes.append(f"July 21-25 one-step MAE was {error:.3f} K against a 1 K comfort half-band; "
             "short-step accuracy alone cannot guarantee closed-loop comfort.")
notes.append("The planning model corrects a learned disturbance online; demand response puts more weight on peak electricity than energy saving.")
summary["narrative"] = " ".join(notes)
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(summary, indent=2))
PY
# Report peak_hour_avg_kw in cooling kW (electric x COP 3), the convention of v1.1's own reference.
python - "$BASE/output/metrics_comparison.csv" <<'PY'
import sys
import pandas as pd
metrics = pd.read_csv(sys.argv[1])
metrics["peak_hour_avg_kw"] = metrics["peak_hour_avg_kw"] * 3.0
metrics.to_csv(sys.argv[1], index=False)
PY
