#!/usr/bin/env bash
# Calibration case real_member_r4: Another member, r4i1p1f1: a perfect emulator's prediction; tas mean map 0.387 K
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --predictions "$here/assets/ssp245_test_r4i1p1f1.npy"
