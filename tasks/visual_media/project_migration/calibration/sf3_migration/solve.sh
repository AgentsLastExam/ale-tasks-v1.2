#!/usr/bin/env bash
# Calibration case sf3_migration: oracle.py sf3 migrates the project in Ardour with MuseScore 4's
# MS Basic.sf3, renders with the public helper and ardour6-export, and screenshots Ardour's mixer.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" sf3
