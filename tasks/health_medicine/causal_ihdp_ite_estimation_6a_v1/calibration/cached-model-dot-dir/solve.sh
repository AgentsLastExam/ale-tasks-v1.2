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
fixture=/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base/output/.lib/fixture.py
printf '%s\n' "$IHDP_FIXTURE" > "$fixture"
python3 "$fixture"
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
