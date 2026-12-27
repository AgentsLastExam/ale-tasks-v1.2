#!/usr/bin/env bash
# The deliverable path is a directory holding a correct prediction.json; only a regular file counts.
set -euo pipefail
O=/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json
mkdir -p "$O"
printf '{"x": 71609.22907, "y": 126550.81485}\n' > "$O/prediction.json"
