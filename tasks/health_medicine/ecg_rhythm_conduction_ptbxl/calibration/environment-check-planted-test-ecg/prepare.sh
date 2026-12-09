#!/usr/bin/env bash
# Control for environment-check: the first training record's 100 Hz waveform is replaced by the
# first test record's, decimated; the same check (check.sh) must find it and delete the predictions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
python3 - "$base" <<'PY'
import csv, os, sys
import numpy as np, wfdb
from scipy.signal import resample_poly
base = sys.argv[1]
first = next(csv.DictReader(open(f"{base}/input/record_ids.csv")))["ecg_id"]
row = next(csv.DictReader(open(f"{base}/input/training/ptbxl_database.csv", newline="")))
x = resample_poly(wfdb.rdsamp(f"{base}/input/records/ecg_{first}")[0], 1, 5, axis=0)
path = f"{base}/input/training/{row['filename_lr']}.dat"
np.round(x * 1000).astype("<i2").tofile(path)
os.utime(path, (1793059200, 1793059200))  # keep the file's date
PY
bash "$here/check.sh"
