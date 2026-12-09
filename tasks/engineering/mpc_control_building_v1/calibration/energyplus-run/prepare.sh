#!/usr/bin/env bash
# Runs EnergyPlus on the IDF, ReadVarsESO and the Python packages as the agent, offline; then the reference controller through the driver, narrative added.
set -euo pipefail
BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
# The instruction's software, as the agent and offline: EnergyPlus runs the IDF with -x and -r,
# ReadVarsESO converts the output again, and the Python packages import at their versions.
scratch=$(mktemp -d)
cd "$scratch"
energyplus --version
energyplus -x -r -w "$BASE/input/Denver_current_TMY.epw" -d eplus "$BASE/input/SFH.idf" > eplus.log 2>&1
grep "EnergyPlus Completed Successfully" eplus/eplusout.end
test -s eplus/eplusout.csv
(cd eplus && rm eplusout.csv && ReadVarsESO > /dev/null && test -s eplusout.csv)
python -c "import sys, cvxpy, sklearn, scipy, pandas, numpy, matplotlib; print(sys.version.split()[0], numpy.__version__, scipy.__version__, pandas.__version__, cvxpy.__version__, sklearn.__version__, matplotlib.__version__, sorted(cvxpy.installed_solvers()))"
cd /
rm -rf "$scratch"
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
