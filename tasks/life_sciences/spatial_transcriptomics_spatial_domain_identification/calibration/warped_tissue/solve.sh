#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths),
# then run prepare.sh, further actions an agent could take, when there is one.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
base=/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base
python "$here/check_export.py" "$base/input/data/151673/spatial/tissue_positions_list.csv" "$base/output/per_slice/151673_umap.csv" >&2
# Match the replay contract while retaining the other slices and the case's test condition.
cp -R "$here/assets/replay/." /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/
