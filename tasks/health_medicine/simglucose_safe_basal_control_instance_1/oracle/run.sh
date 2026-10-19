#!/usr/bin/env bash
set -euo pipefail
out=/home/user/simglucose_safe_basal_control_instance_1/base/output
mkdir -p "$out/submission"
cp controller.py metadata.json "$out/submission/"
