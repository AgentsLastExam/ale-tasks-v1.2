#!/usr/bin/env bash
# Calibration case: an independent base-R implementation fits the model live.
set -euo pipefail
exec Rscript "$(dirname "$0")/solve.R"
