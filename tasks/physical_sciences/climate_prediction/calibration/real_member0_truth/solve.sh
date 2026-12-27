#!/usr/bin/env bash
# Calibration case real_member0_truth: CESM2 ssp245 r10i1p1f1 itself, the member-0 truth
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --predictions "$here/assets/ssp245_test_r10i1p1f1.npy"
