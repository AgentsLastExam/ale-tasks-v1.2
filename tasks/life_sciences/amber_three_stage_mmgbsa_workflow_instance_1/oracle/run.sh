#!/usr/bin/env bash
set -euo pipefail
output=/home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/output
mkdir -p "$output"
cp assets/submit_min.sh assets/submit_prod.sh assets/submit_mmgbsa.sh assets/FINAL_RESULTS_MMGBSA.dat "$output/"
