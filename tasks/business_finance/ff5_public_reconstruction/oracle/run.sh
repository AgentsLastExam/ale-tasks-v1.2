#!/usr/bin/env bash
set -euo pipefail
output=/home/user/ff5_public_reconstruction/base/output
mkdir -p "$output"
cp assets/ff5_factors_monthly_2015_onward.csv "$output/"
