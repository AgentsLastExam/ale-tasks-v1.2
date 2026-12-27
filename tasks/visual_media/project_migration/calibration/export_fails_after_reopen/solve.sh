#!/usr/bin/env bash
# Calibration case export_fails_after_reopen: oracle.py hang does the solution, then adds a Lua DSP
# to the master that hangs once it has processed 300 s of audio.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" hang
