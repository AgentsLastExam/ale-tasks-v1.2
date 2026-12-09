#!/usr/bin/env bash
# Calibration case real_member_r11: Another member, r11i1p1f1: a perfect emulator's prediction, within internal variability
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --predictions "$here/assets/ssp245_test_r11i1p1f1.npy"
