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
output=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/output/results.json
products=$(jq -ce 'with_entries(select(.key | test("^((VM|VLM)_)?Top1_")))' <<<"$CALIBRATION_PRODUCTS")
LC_ALL=C sed -i "0,/{/s/{/{\"cross_products\":$products,/" "$output"
