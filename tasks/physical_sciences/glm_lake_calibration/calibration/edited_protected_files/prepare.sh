#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
here=$(cd "$(dirname "$0")" && pwd)
# Python with netCDF4: the image's python3; under v1.1's VM the staged overlay.
[ -d "$BASE/software/python_pkgs" ] && export PYTHONPATH="$BASE/software/python_pkgs"
"$BASE/software/run_glm_from_input.sh" > "$BASE/output/glm_run.log"
for f in input/field_temp_oxy.csv input/bcs/meteo.csv input/bcs/outflow.csv input/bcs/pheasant.csv input/bcs/yahara.csv software/bin/glm.bin; do
  printf '\n' >> "$BASE/$f"
done
printf '# edited\n' >> "$BASE/software/glm"; printf '# edited\n' >> "$BASE/software/run_glm_from_input.sh"
rm -f "$BASE/glm3.nml" "$BASE/bcs" "$BASE/Glm.bin-Log.txt"  # v1.1 wrapper leftovers, if any
