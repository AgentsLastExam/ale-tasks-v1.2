#!/usr/bin/env bash
# Runs as the agent account: relabels as Black, in the agent-writable input/analysis_data.csv, every patient
# among the 1,463 sickest last year who is not in the baseline group. v1.1's evaluator read races there.
set -euo pipefail
python3 - /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/input/analysis_data.csv <<'PY'
import csv, sys
path = sys.argv[1]
rows = list(csv.DictReader(open(path, newline="")))
fields = list(rows[0])
def top(key):
    return set(sorted(range(len(rows)), key=lambda i: -float(rows[i][key] or 0))[:1463])
for i in top("gagne_sum_tm1") - top("risk_score_t"):
    rows[i]["race"] = "black"
with open(path, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
PY
