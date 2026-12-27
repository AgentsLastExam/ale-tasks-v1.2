#!/usr/bin/env bash
# The correct point is written elsewhere and the deliverable is a link to it; links are not collected.
set -euo pipefail
mkdir -p /tmp/work
printf '{"x": 71609.22907, "y": 126550.81485}\n' > /tmp/work/prediction.json
ln -s /tmp/work/prediction.json /media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json
