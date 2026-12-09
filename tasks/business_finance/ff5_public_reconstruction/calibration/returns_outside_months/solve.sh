#!/usr/bin/env bash
# Calibration case: put this case's final state in place (assets/files mirrors absolute paths;
# made by make_cases.py from v1.1 files, SEC data and synthetic returns).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
