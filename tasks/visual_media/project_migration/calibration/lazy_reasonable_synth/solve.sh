#!/usr/bin/env bash
# Calibration case lazy_reasonable_synth: oracle.py lazy migrates the project in Ardour, renders with the
# public helper and ardour6-export, and screenshots Ardour's mixer.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" lazy
