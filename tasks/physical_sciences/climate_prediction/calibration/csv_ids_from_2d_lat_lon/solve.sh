#!/usr/bin/env bash
# Calibration case csv_ids_from_2d_lat_lon: Scenario interpolation; CSV IDs from data.zarr's 2-D lat and lon, whose first lon column the override corrects
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" --csv lat_lon_2d
