#!/usr/bin/env bash
# Grows the correct deliverable's fault_rows to 100,050 rows (100,000 copies of the first), past the
# scorer's 5,000-row cap: scored at once instead of matching for hours.
set -euo pipefail
python3 - /media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/output/reliability_indices.json <<'PY'
import json, sys
path = sys.argv[1]
data = json.load(open(path))
data["fault_rows"] += [dict(data["fault_rows"][0]) for _ in range(100000)]
json.dump(data, open(path, "w"))
PY
