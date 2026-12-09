#!/usr/bin/env bash
# Reference controller run through the driver; results_summary.json rewritten without the driver's fields, narrative as a list, with a byte-order mark.
set -euo pipefail
BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
cd "$BASE/input"
python benchmark_driver.py --controller controller.py --baseline canonical_baseline.csv \
    --output-dir "$BASE/output" > /dev/null
# Rewrite results_summary.json as the agent's own document: no driver_version, driver_sha256 or
# controller_sha256, the narrative as a list of sentences under another key, a UTF-8 byte-order mark.
python - "$BASE/output/results_summary.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
driver = json.loads(path.read_text())
document = {
    "notes": [
        "Energy saving: the zone floats near the top of the comfort band.",
        "Demand response: the house is precooled before 17:00 and cooling on peak is avoided.",
        "The thermal model is a deviation RC model with a learned disturbance term.",
    ],
    "results": {"policies": driver["metrics"], "one_step_validation": driver["model_validation"]},
}
path.write_bytes(b"\xef\xbb\xbf" + json.dumps(document, indent=2).encode("utf-8"))
PY
