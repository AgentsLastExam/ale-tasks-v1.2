#!/usr/bin/env bash
set -euo pipefail
output=/home/user/climate_prediction/base/output
mkdir -p "$output"
cp -a assets/processed assets/submissions "$output/"
