#!/usr/bin/env bash
# Reference controller run through the driver, narrative added, RC logs with the agent's own key names.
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
# Rewrite both RC logs with the agent's own key names (v1.1 read only mae_test and three aliases).
python - "$BASE/output" <<'PY'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
for name in ("rc_log_energy_saving.json", "rc_log_demand_response.json"):
    log = json.loads((out / name).read_text())
    rewritten = {"rc_model": log["model"],
                 "validation_july_21_25": {"one_step_mae_k": log["metrics"]["mae_test"],
                                           "one_step_rmse_k": log["metrics"]["rmse_test"]}}
    (out / name).write_text(json.dumps(rewritten, indent=2))
PY
