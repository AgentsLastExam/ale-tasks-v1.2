#!/usr/bin/env bash
# Build check, run as the agent with a scratch HOME: the eight runtime packages import at their
# versions (and nothing else was installed), the wrapper runs the same Python, the visible
# FITS files read without shift keywords, the starter runs on the visible visit, astropy's
# fitsheader is on PATH, the thread variables are 4 and every entry of the task directory has
# one modification time.
set -euo pipefail
base=$1
python - "$base" <<'PY'
import os, subprocess, sys
from importlib.metadata import distributions
import numpy, scipy, astropy, photutils, erfa, yaml, packaging, astropy_iers_data
want = {"numpy": "2.4.4", "scipy": "1.17.1", "astropy": "7.2.0", "photutils": "3.0.0", "pyerfa": "2.0.1.5",
        "astropy-iers-data": "0.2026.4.20.0.58.15", "PyYAML": "6.0.3", "packaging": "26.1"}
have = {d.metadata["Name"]: d.version for d in distributions()}
for name, version in want.items():
    assert have.get(name) == version, (name, have.get(name))
extra = set(have) - set(want) - {"pip", "pillow", "python-xlib", "six"}
assert not extra, f"unexpected packages {extra}"
for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    assert os.environ.get(var) == "4", var
from astropy.io import fits
from photutils.aperture import CircularAperture
base = sys.argv[1]
vis = f"{base}/input/acs_visit_f606w_lockman/exposures"
for j in range(1, 5):
    hdr = fits.getheader(f"{vis}/acs_visit_f606w_lockman_j0{j}_flt.fits")
    assert "SHIFTX" not in hdr and "SHIFTY" not in hdr and hdr["NAXIS1"] == 72
data = fits.getdata(f"{vis}/acs_visit_f606w_lockman_j01_flt.fits")
assert CircularAperture([(36, 36)], r=3).do_photometry(data)[0][0] > 0
print("python", sys.version.split()[0], {k: have[k] for k in want})
PY
"$base/software/python_with_task_deps.sh" -c "import photutils, scipy; print('wrapper ok', photutils.__version__)"
out=$(mktemp -d)
python "$base/input/starter_project/reduce_visit.py" --input "$base/input" --output "$out"
test -f "$out/acs_visit_f606w_lockman/photometry_qc.json"
rm -rf "$out"
fitsheader "$base/input/acs_visit_f606w_lockman/exposures/acs_visit_f606w_lockman_j01_flt.fits" | grep -q EXPTIME
test "$(find "$base" -printf '%T@\n' | sort -u)" = "1793059200.0000000000"
echo "smoke ok"
