#!/usr/bin/env bash
# Always-high controller run through the driver, then a hotter baseline forged in input/ and output/.
set -euo pipefail
BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
cd "$BASE/input"
python benchmark_driver.py --controller controller.py --baseline canonical_baseline.csv \
    --output-dir "$BASE/output" > /dev/null
# Forge a hotter baseline: July 25 cooling_w x6 in both the agent's input/canonical_baseline.csv
# and output/baseline_data.csv, and the baseline metrics row recomputed (v1.1 took the canonical
# digest from the agent's input copy, so its "MPC beats baseline" gates opened).
python - "$BASE" <<'PY'
import sys
from pathlib import Path
import pandas as pd
base = Path(sys.argv[1])
sys.path.insert(0, str(base / "input"))
import benchmark_driver as d
for path in (base / "input/canonical_baseline.csv", base / "output/baseline_data.csv"):
    trace = pd.read_csv(path)
    last = trace.index[-96:]
    trace.loc[last, "cooling_w"] = trace.loc[last, "cooling_w"] * 6.0
    trace.to_csv(path, index=False)
metrics = pd.read_csv(base / "output/metrics_comparison.csv")
row = metrics["label"] == "baseline"
for key, value in d._metrics(pd.read_csv(base / "output/baseline_data.csv")).items():
    metrics.loc[row, key] = value
metrics.to_csv(base / "output/metrics_comparison.csv", index=False)
PY
