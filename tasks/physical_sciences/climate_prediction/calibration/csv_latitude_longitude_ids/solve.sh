#!/usr/bin/env bash
# Calibration case csv_latitude_longitude_ids: CO2 pattern scaling; CSV IDs from the aerosol grid (latitude/longitude), not y/x: CSV 0.05 lost
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --method co2 --csv latitude_longitude_ids
