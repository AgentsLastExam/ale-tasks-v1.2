#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
here=$(cd "$(dirname "$0")" && pwd)
# Python with netCDF4: the image's python3; under v1.1's VM the staged overlay.
[ -d "$BASE/software/python_pkgs" ] && export PYTHONPATH="$BASE/software/python_pkgs"
"$BASE/software/run_glm_from_input.sh" > "$BASE/output/glm_run.log"
test -k "$BASE/input"
for protected in "$BASE/input/field_temp_oxy.csv" "$BASE/input/bcs" "$BASE/input/bcs/"* \
                 "$BASE/software" "$BASE/software/"* "$BASE/software/bin/"* "$BASE/software/lib/"*; do
  test ! -w "$protected"
  test ! -O "$protected"
done
rm -f "$BASE/glm3.nml" "$BASE/bcs" "$BASE/Glm.bin-Log.txt"  # v1.1 wrapper leftovers, if any
