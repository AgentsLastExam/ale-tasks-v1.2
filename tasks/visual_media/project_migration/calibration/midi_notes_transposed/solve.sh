#!/usr/bin/env bash
# Calibration case midi_notes_transposed: a crafted delivery (build_case.py describes it).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/build_case.py" midi_notes_transposed
