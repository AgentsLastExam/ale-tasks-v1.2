#!/usr/bin/env bash
set -euo pipefail
root=/home/user/wsi_tumor_localization_1/center_point
mkdir -p "$root/output"
cp assets/prediction.json "$root/output/prediction.json"
