#!/usr/bin/env bash
# Calibration case: an independent implementation computes every deliverable live.
set -euo pipefail
exec python "$(dirname "$0")/solve.py"
