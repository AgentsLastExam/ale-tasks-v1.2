#!/usr/bin/env bash
# Build-time smoke test, run as the agent: the agent's Python imports its image-analysis stack,
# ImageMagick reads the photo, CellProfiler's own Python builds a small pipeline with
# cellprofiler_core (smoke_pipeline.py), and the Task's software/cellprofiler runs it headless
# on the photo and exports a non-empty object table.
set -euo pipefail
base=$1
python -c 'import numpy, scipy, skimage, sklearn, pandas, matplotlib, PIL.Image; PIL.Image.Resampling.LANCZOS'
identify "$base/input/6-1.jpg"
[ "$("$base/software/cellprofiler" --version | tail -1)" = 4.2.8 ]
[ "$(cellprofiler --version | tail -1)" = 4.2.8 ]
work=$(mktemp -d)
/opt/cellprofiler-4.2.8/bin/python /tmp/smoke/smoke_pipeline.py "$work/smoke.cppipe"
"$base/software/cellprofiler" -c -r -p "$work/smoke.cppipe" -i "$base/input" -o "$work/out" > "$work/log" 2>&1 \
    || { cat "$work/log"; exit 1; }
rows=$(($(wc -l < "$work/out/Spots.csv") - 1))
echo "smoke pipeline: $rows objects"
[ "$rows" -gt 100 ]
rm -rf "$work"
