#!/usr/bin/env bash
# Build-time check, run as the agent with a scratch HOME and no network use: the Python QA
# packages and their versions, plain `python3`/`octave` on PATH, and a matRad plan through the
# task's own wrapper with a display server running and DISPLAY set (the desktop's state), where
# v1.1's Octave aborted as soon as matRad opened its waitbar.
# usage: smoke_test.sh <task base dir> <scratch dir> <directory of smoke_test.m>
set -euo pipefail
base=$1; cd "$2"; here=$3
python3 - <<'PY'
import sys, importlib
assert sys.version.split()[0] == "3.10.8", sys.version
want = {"pydicom": "3.0.1", "numpy": "2.2.6", "scipy": "1.15.3", "skimage": "0.25.2", "matplotlib": "3.10.9",
        "PIL": "12.2.0", "pymedphys": "0.41.0", "numba": "0.65.0", "h5py": "3.16.0", "tqdm": "4.68.2"}
for mod, ver in want.items():
    m = importlib.import_module(mod)
    assert m.__version__ == ver, (mod, m.__version__)
import site; assert not site.ENABLE_USER_SITE
import numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from pymedphys import gamma
a = np.zeros((10, 10, 10)); a[3:7, 3:7, 3:7] = 1.0; ax = tuple(np.arange(10.0) for _ in range(3))
g = gamma(ax, a, ax, a, dose_percent_threshold=3, distance_mm_threshold=3, lower_percent_dose_cutoff=10)
assert np.nanmax(g) == 0
print("python ok", sys.executable)
PY
test "$(command -v python3)" = /usr/local/bin/python3
octave --no-gui --eval 'disp(version())' | grep -qx 6.4.0
Xvnc :77 -depth 24 -geometry 1280x800 -SecurityTypes None > xvnc.log 2>&1 &
xpid=$!
for _ in $(seq 50); do [ -e /tmp/.X11-unix/X77 ] && break; sleep 0.2; done
status=0
DISPLAY=:77 "$base/software/run_matrad.sh" "$here/smoke_test.m" > matrad.log 2>&1 || status=$?
kill "$xpid" || true
cat matrad.log | tail -5
[ "$status" = 0 ] && grep -q MATRAD_SMOKE_OK matrad.log
