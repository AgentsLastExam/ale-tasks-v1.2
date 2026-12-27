#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if [ -d "$here/assets/files" ]; then
  cd "$here/assets/files"
  find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
    dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
  done
fi
deck=/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/inputs/qe/bands/pw.in
sed -i '/^K_POINTS/,$d' "$deck"
cat >> "$deck" <<'EOF'
K_POINTS crystal_b
5
0 0 0 46
0.3333333333 0.3333333333 0 23
0.5 0 0 23
0.6666666667 -0.3333333333 0 46
0 0 0 1
EOF
