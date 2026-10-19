#!/usr/bin/env bash
set -euo pipefail
output=/home/user/prostate_imrt_matrad_reproduction/base/output
base=/home/user/prostate_imrt_matrad_reproduction/base
exec bash "$base/software/run_matrad.sh" python assets/package_submission.py \
  --mode gold --gold-dicom-dir assets/gold \
  --workspace-mat assets/replay_state.mat --out "$output"
