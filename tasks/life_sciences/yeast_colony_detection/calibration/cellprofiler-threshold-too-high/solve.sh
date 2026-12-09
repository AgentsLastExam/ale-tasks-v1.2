#!/usr/bin/env bash
# Calibration case (negative): a workflow done entirely in CellProfiler, live and headless: the
# pipeline from build_pipeline.py (red minus green, masked, manual threshold 0.08) run with the
# Task's software/cellprofiler; its object table is the deliverable and the pipeline stays in workflow/.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/yeast_colony_detection/base
out=$base/output
mkdir -p "$out/workflow" "$out/measurements"
/opt/cellprofiler-4.2.8/bin/python "$here/build_pipeline.py" "$out/workflow/RedColonies.cppipe" 0.08
"$base/software/cellprofiler" -c -r -p "$out/workflow/RedColonies.cppipe" -i "$base/input" \
    -o "$out/workflow/cellprofiler_output"
cp "$out/workflow/cellprofiler_output/RedColonies.csv" "$out/measurements/RedColonies.csv"
rows=$(($(wc -l < "$out/measurements/RedColonies.csv") - 1))
printf '{"colony_count": %d}\n' "$rows" > "$out/answer.json"
