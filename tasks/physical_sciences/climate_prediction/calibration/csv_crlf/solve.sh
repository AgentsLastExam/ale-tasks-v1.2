#!/usr/bin/env bash
# Calibration case csv_crlf: Scenario interpolation; CSV with CRLF line endings
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --csv crlf
