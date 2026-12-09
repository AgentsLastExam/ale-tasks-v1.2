#!/usr/bin/env bash
set -e
BASE="${BASE:-/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base}"
rm -f "$BASE/reference.7z"
mkdir -p "$BASE/reference"
{ echo "cell_id,cell_type"; tail -n +2 "$BASE/output/predictions.csv"; } > "$BASE/reference/ground_truth.csv"
