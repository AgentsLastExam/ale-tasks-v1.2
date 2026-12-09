#!/usr/bin/env bash
# Calibration case: output/machining.FCStd is not a FreeCAD project (random bytes).
set -euo pipefail
head -c 5000 /dev/urandom > /media/user/data/agenthle/engineering/gcode/125162_319/output/machining.FCStd
