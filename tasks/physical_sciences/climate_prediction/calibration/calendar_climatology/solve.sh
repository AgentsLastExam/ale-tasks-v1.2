#!/usr/bin/env bash
# Calibration case calendar_climatology: Training calendar-month climatology, no forcing: monthly and pr thresholds only
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method climatology
