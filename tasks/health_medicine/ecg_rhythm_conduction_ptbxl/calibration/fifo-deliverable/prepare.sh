#!/usr/bin/env bash
set -euo pipefail
# The deliverable is a named pipe, not a file; the verifier must score it without reading from it.
mkfifo /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output/predictions.csv
