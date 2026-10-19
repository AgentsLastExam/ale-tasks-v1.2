#!/usr/bin/env bash
set -euo pipefail
output=/home/user/tcga_brca_deg_analysis/base/output
mkdir -p "$output"
cp -a assets/. "$output/"
