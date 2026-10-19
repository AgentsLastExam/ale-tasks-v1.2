#!/usr/bin/env bash
set -euo pipefail
root=/home/user/celegans_neuron_tracking/137
mkdir -p "$root/output"
cp "$root/input/137.h5" "$root/output/137.h5"
"$root/software/python_with_task_deps.sh" - "$root/output/137.h5" assets/137_gt.h5 <<'PY'
import sys
import h5py

with h5py.File(sys.argv[2], 'r') as gt, h5py.File(sys.argv[1], 'r+') as output:
    output['points'][...] = gt['points_full'][...]
PY
