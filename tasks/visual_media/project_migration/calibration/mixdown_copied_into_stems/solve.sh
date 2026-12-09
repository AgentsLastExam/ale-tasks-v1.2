#!/usr/bin/env bash
# Calibration case mixdown_copied_into_stems: oracle.py mixcopy migrates the project in Ardour, renders with the
# public helper and ardour6-export, and screenshots Ardour's mixer.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" mixcopy
