#!/usr/bin/env bash
# Calibration case lost_custom_soundfont: oracle.py lostsf migrates the project in Ardour with a
# soundfont kept outside the project, renders it audibly, and screenshots Ardour's mixer.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" lostsf
