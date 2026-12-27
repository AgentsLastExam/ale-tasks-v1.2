#!/usr/bin/env bash
# Separate verification in a fresh VM of the Task image with no agent process: see verify.py.
# ORBIT_VERIFY_PYTHON is the image's /opt/python (3.12, with PyYAML).
set -euo pipefail
export PYTHONUTF8=1
exec "$ORBIT_VERIFY_PYTHON" -I verify.py
