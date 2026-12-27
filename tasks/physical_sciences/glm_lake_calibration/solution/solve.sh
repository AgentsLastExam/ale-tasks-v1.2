#!/usr/bin/env bash
# Reference solution, live: calibrate.py tunes the namelist with real GLM runs and writes the
# best values into input/glm3.nml; the staged wrapper then runs that namelist once, so
# output/output.nc is its own output.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
python3 "$here/calibrate.py"
"$BASE/software/run_glm_from_input.sh" > "$BASE/output/glm_final_run.log"
test -s "$BASE/output/output.nc"
