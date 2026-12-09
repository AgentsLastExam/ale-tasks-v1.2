#!/usr/bin/env bash
# Grows each of the three tables of the correct deliverable to exactly 5,000 rows, the scorer's cap,
# by repeating the reference rows: the slowest file the scorer still matches.
set -euo pipefail
python3 - /media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/output/reliability_indices.json <<'PY'
import json, sys
path = sys.argv[1]
data = json.load(open(path))
for table in ("fault_rows", "device_fault_rows", "scheduled_rows"):
    rows = data[table]
    data[table] = [dict(rows[i % len(rows)]) for i in range(5000)]
json.dump(data, open(path, "w"))
PY
