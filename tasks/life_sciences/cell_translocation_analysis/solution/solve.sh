#!/usr/bin/env bash
# Reference solution: segments the 26 wells with CellProfiler 4.2.8 headless, using a pipeline
# make_pipeline.py builds with CellProfiler's API and this solution's own settings (not the
# tutorial's), then applies the instruction's rule to CellProfiler's Nuclei.csv (answer.py).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
BASE=/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base
work=$(mktemp -d)
/opt/cellprofiler-4.2.8/bin/python "$here/make_pipeline.py" "$work/pipeline.cppipe"
cellprofiler -c -r -p "$work/pipeline.cppipe" -i "$BASE/input/images" -o "$work/out" > "$work/cellprofiler.log" 2>&1 \
    || { tail -40 "$work/cellprofiler.log"; exit 1; }
python "$here/answer.py" "$work/out" "$BASE/input/images/Translocation_doses_and_controls.csv" "$BASE/output"
rm -rf "$work"
