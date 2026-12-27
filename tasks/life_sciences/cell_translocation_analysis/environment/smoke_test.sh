#!/usr/bin/env bash
# Build-time smoke test, run as the agent: the agent's Python imports the Task's analysis stack at
# the locked versions, CellProfiler's own Python imports cellprofiler_core, and `cellprofiler -c -r`
# runs a small headless pipeline on two of the Task's images and exports their measurements.
set -euo pipefail
base=$1
python - <<'PY'
import imageio, matplotlib.pyplot, networkx, numpy, pandas, PIL, scipy, skimage, tifffile
got = (numpy.__version__, scipy.__version__, pandas.__version__, skimage.__version__, tifffile.__version__)
assert got == ("2.2.6", "1.17.1", "2.2.3", "0.25.2", "2025.5.10"), got
print("python", *got, matplotlib.__version__)
PY
cellprofiler --version
/opt/cellprofiler-4.2.8/bin/python -c 'import cellprofiler, cellprofiler_core, centrosome, javabridge, bioformats; print("cellprofiler", cellprofiler.__version__)'
work=$(mktemp -d)
mkdir "$work/in"
cp "$base/input/images/BBBC013_A01_s1_w1.tif" "$base/input/images/BBBC013_A01_s1_w2.tif" "$work/in/"
/opt/cellprofiler-4.2.8/bin/python /tmp/smoke/smoke_pipeline.py "$work/smoke.cppipe"
cellprofiler -c -r -p "$work/smoke.cppipe" -i "$work/in" -o "$work/out" > "$work/run.log" 2>&1 || { cat "$work/run.log"; exit 1; }
python - "$work/out/Image.csv" <<'PY'
import sys, pandas
image = pandas.read_csv(sys.argv[1])
assert len(image) == 2 and (image["Intensity_MeanIntensity_Smoke"] > 0).all(), image
print("cellprofiler smoke:", image["Intensity_MeanIntensity_Smoke"].round(4).tolist())
PY
rm -rf "$work"
