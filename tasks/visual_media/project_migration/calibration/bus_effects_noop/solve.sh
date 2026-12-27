#!/usr/bin/env bash
# Calibration case bus_effects_noop: oracle.py noop migrates the project in Ardour with a unity
# ACE Amplifier or a flat ACE EQ on the group and master buses, renders, and screenshots.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" noop
