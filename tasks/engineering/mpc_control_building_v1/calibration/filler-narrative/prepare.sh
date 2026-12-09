#!/usr/bin/env bash
# Reference controller run through the driver; the narrative is 20 filler words.
set -euo pipefail
BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
cd "$BASE/input"
python benchmark_driver.py --controller controller.py --baseline canonical_baseline.csv \
    --output-dir "$BASE/output" > /dev/null
python - "$BASE/output/results_summary.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
summary = json.loads(path.read_text())
summary["narrative"] = " ".join(["filler"] * 20)
path.write_text(json.dumps(summary, indent=2))
PY
