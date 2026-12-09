#!/usr/bin/env bash
# Calibration case small_cnn_direct: Kimi K3's v1.1 per-month CNN from the forcing maps, trained live (Lightning) on every training month with no holdout: tas mean map 6.9 K
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/train_cnn.py"
python "$here/solve.py" --predictions /tmp/cnn_predictions.npy
