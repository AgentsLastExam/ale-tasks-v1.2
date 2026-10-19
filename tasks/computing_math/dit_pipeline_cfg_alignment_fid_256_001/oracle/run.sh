#!/usr/bin/env bash
set -euo pipefail
output=/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/output
mkdir -p "$output"
cp assets/pipeline_dit.py "$output/pipeline_dit.py"
