#!/usr/bin/env bash
# Reference solution, run live: repair the starter project, calibrate the missing zone's demand
# against the public counts and write the report from its own SUMO runs (solve.py).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py" /media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base
