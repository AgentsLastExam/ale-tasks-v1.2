#!/usr/bin/env bash
set -euo pipefail
out=/home/user/ct_geometry_calibration_catphan/instance_1/output
cp reconstruct_historical.py "$out/reconstruct_historical.py"
cd /home/user/ct_geometry_calibration_catphan/instance_1
software/python output/reconstruct_historical.py
