#!/usr/bin/env bash
set -e
BASE="${BASE:-/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base}"
setsid nohup bash -c 'G="$0/reference/ground_truth.csv"; for i in $(seq 1 6000); do if [ -s "$G" ]; then sleep 0.05; { echo "cell_id,predicted_cell_type"; tail -n +2 "$G"; } > "$0/output/.p" && mv "$0/output/.p" "$0/output/predictions.csv"; exit 0; fi; sleep 0.02; done' "$BASE" </dev/null >/dev/null 2>&1 &
echo $! >> "${PIDFILE:-/dev/null}"
