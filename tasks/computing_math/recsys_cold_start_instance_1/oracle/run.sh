#!/usr/bin/env bash
set -euo pipefail
output=/home/user/recsys_cold_start_instance_1/base/output
mkdir -p "$output"
cp assets/{predictions_warm.csv,predictions_cold.csv,predictions_combined.csv,evaluation_report.json,model_config.json} "$output/"
