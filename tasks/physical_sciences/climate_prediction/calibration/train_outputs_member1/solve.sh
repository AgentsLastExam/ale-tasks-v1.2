#!/usr/bin/env bash
# Calibration case train_outputs_member1: Scenario interpolation; train_outputs from member 1 instead of member 0
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors member1_outputs
