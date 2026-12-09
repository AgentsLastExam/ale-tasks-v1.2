#!/usr/bin/env bash
# The deliverable is a FIFO; the verifier must not block on it.
set -euo pipefail
mkfifo /media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json
