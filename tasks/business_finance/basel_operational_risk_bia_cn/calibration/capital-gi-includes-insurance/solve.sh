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
  printf '%s\n' "$BIA_REFERENCE_LOG" > /media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/output/execution_log.txt
fi
if [ -f "$here/prepare.sh" ]; then bash "$here/prepare.sh"; fi
