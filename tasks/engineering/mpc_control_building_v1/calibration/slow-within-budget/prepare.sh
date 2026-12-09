#!/usr/bin/env bash
# The reference controller plus 0.04 s per select_action, printing, writing $TMPDIR and importing cvxpy, scikit-learn, SciPy and Matplotlib; only the narrative is written.
set -euo pipefail
BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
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
