#!/usr/bin/env bash
# Calibration case copy_ssp370_member0: ssp370's member 0 over the test months copied through
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method copy_ssp370
