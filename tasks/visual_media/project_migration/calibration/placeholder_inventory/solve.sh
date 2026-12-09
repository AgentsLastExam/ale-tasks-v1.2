#!/usr/bin/env bash
# Calibration case placeholder_inventory: a crafted delivery (build_case.py describes it).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/build_case.py" placeholder_inventory
