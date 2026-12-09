#!/usr/bin/env bash
set -euo pipefail
M=/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base/input/starter_project/test_scenarios_L3.json
python3 - "$M" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p))
for s in d["scenarios"]:
    if s["id"] == "S66":
        s["replay"].pop("variants", None)
json.dump(d, open(p, "w"), indent=2)
PY
