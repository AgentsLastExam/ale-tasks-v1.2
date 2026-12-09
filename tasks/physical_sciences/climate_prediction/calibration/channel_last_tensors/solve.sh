#!/usr/bin/env bash
# Calibration case channel_last_tensors: Scenario interpolation; the three tensors saved channel-last, (N, 48, 72, C): the shape gate fails
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --tensors channel_last
