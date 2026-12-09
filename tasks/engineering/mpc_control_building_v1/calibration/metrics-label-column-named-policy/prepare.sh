#!/usr/bin/env bash
# Reference controller run through the driver, narrative added, metrics row column named policy.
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
summary["narrative"] = (
    "The energy-saving policy lets the zone float toward the top of the comfort band and cools in "
    "the cheaper hours; the demand-response policy precools the house before 17:00 so that little "
    "cooling runs on peak. The thermal model is a deviation RC model with a learned disturbance, "
    "validated on July 21-25."
)
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(summary, indent=2))
PY
# Name the row column of metrics_comparison.csv "policy" (v1.1 required "label").
python - "$BASE/output/metrics_comparison.csv" <<'PY'
import sys
import pandas as pd
metrics = pd.read_csv(sys.argv[1]).rename(columns={"label": "policy"})
metrics.to_csv(sys.argv[1], index=False)
PY
