#!/usr/bin/env bash
# Calibration case (negative): the positive CellProfiler workflow (red minus green, masked,
# manual threshold 0.03) run live and headless, but with IdentifyPrimaryObjects' default
# "Discard objects touching the border of the image", which on a masked image also discards the
# red colonies crossed by or touching the mask edge; its object table is the deliverable.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/yeast_colony_detection/base
out=$base/output
mkdir -p "$out/workflow" "$out/measurements"
/opt/cellprofiler-4.2.8/bin/python "$here/build_pipeline.py" "$out/workflow/RedColonies.cppipe" 0.03
"$base/software/cellprofiler" -c -r -p "$out/workflow/RedColonies.cppipe" -i "$base/input" \
    -o "$out/workflow/cellprofiler_output"
cp "$out/workflow/cellprofiler_output/RedColonies.csv" "$out/measurements/RedColonies.csv"
rows=$(($(wc -l < "$out/measurements/RedColonies.csv") - 1))
printf '{"colony_count": %d}\n' "$rows" > "$out/answer.json"
