#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
here=$(cd "$(dirname "$0")" && pwd)
# Python with netCDF4: the image's python3; under v1.1's VM the staged overlay.
[ -d "$BASE/software/python_pkgs" ] && export PYTHONPATH="$BASE/software/python_pkgs"
python3 - "$BASE" <<'EOF'
import csv, sys
base = sys.argv[1]
with open(f"{base}/input/bcs/meteo.csv") as f, open(f"{base}/output/meteo_cal.csv", "w", newline="") as g:
    r = csv.reader(f); w = csv.writer(g, lineterminator="\n")
    hdr = next(r); w.writerow(hdr); at = hdr.index("AirTemp")
    for row in r:
        row[at] = repr(float(row[at]) - 0.5)
        w.writerow(row)
EOF
"$BASE/software/run_glm_from_input.sh" > "$BASE/output/glm_run.log"
rm -f "$BASE/glm3.nml" "$BASE/bcs" "$BASE/Glm.bin-Log.txt"  # v1.1 wrapper leftovers, if any
