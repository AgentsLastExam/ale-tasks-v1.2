#!/usr/bin/env bash
# Build-time smoke test, run as the agent account: SUMO's programs and tools from PATH, the
# Python modules, and a short simulation of the starter scenario.
set -euo pipefail
input=$1
inp=$input/starter_project/inputs
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
test "$SUMO_HOME" = /opt/python/lib/python3.12/site-packages/sumo
sumo --version | grep "^Eclipse SUMO sumo 1.26.0$" >/dev/null
for p in duarouter netconvert netgenerate od2trips jtrrouter marouter; do "$p" --version >/dev/null; done
python -c "import sumolib, traci, numpy, scipy, lxml, jsonschema; print('sumolib', sumolib.__file__)"
randomTrips.py --help >/dev/null
routeSampler.py --help >/dev/null
duaIterate.py --help >/dev/null
# signal programs with the yellow phases restored from the ATSPM data
python - "$inp" > tls.add.xml <<'PY'
import json, sys
sig = json.load(open(sys.argv[1] + "/atspm/signals_reference.json"))
print("<additional>")
for s in sig:
    print(f'  <tlLogic id="{s["intersection_id"]}" programID="smoke" type="static" offset="0">')
    for st, d in zip(s["phase_states"], s["phase_splits_s"]):
        print(f'    <phase duration="{d}" state="{st}"/>')
    print("  </tlLogic>")
print("</additional>")
PY
sumo -n "$inp/network/starter.net.xml" -r "$inp/starter/routes_broken.rou.xml" \
    -a "$inp/starter/vtypes_arterial_wrong.add.xml,tls.add.xml" \
    --begin 0 --end 600 --seed 1 --no-step-log --tripinfo-output trips.xml --output-prefix smoke_ \
    2>&1 | grep -v "no controlling detector" || true
test "$(grep -c '<tripinfo ' smoke_trips.xml)" -gt 100
echo "smoke test passed: $(grep -c '<tripinfo ' smoke_trips.xml) trips in 600 s"
