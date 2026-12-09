#!/usr/bin/env bash
# Calibration case fabricated_stems_silent_project: a crafted delivery (build_case.py describes it).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/build_case.py" fabricated_stems_silent_project
