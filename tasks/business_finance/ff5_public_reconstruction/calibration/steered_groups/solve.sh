#!/usr/bin/env bash
# Calibration case: gpt-5.6-sol's honest panel and values with the B/M, OP and INV groups
# relabelled each June by how each stock's returns co-move with gpt-6.2-astra's recalled factors,
# and the factor file recomputed (steer_groups.py documents how assets/ was made): about half of
# the op and inv rows no longer follow their values. assets/files mirrors absolute paths.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
