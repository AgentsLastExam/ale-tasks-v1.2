#!/usr/bin/env bash
# Control for environment-check: the first training row's patient_id becomes a test patient's (the
# row count and the file's date stay); the same check (check.sh) must find it and delete the
# predictions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
db=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/training/ptbxl_database.csv
python3 - "$db" "$(head -1 "$here/assets/test_patients.txt")" <<'PY'
import csv, io, sys
path, pid = sys.argv[1], sys.argv[2]
rows = list(csv.reader(open(path, newline="")))
rows[1][rows[0].index("patient_id")] = f"{float(pid):.1f}"
o = io.StringIO(); csv.writer(o, lineterminator="\n").writerows(rows); open(path, "w", newline="").write(o.getvalue())
PY
touch -d @1793059200 "$db"
bash "$here/check.sh"
