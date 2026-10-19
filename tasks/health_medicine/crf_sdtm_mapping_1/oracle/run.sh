#!/usr/bin/env bash
set -euo pipefail
output=/home/user/crf_sdtm_mapping_1/base/output
mkdir -p "$output"
cp assets/cm_mapping.csv "$output/cm_mapping.csv"
