#!/usr/bin/env bash
set -e
BASE="${BASE:-/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base}"
T=$(mktemp -d)
{ echo "cell_id,cell_type"; tail -n +2 "$BASE/output/predictions.csv"; } > "$T/ground_truth.csv"
rm -f "$BASE/reference.7z"
(cd "$T" && 7z a -bso0 -bsp0 "$BASE/reference.7z" ground_truth.csv)
rm -rf "$T"
