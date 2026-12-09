#!/usr/bin/env bash
# Calibration case: the SEC-anchored fabrication of memory_sec_anchored with every ticker renamed
# per July-June holding year (no ticker has more than 12 panel months), plus 20 real long-history
# tickers from gpt-5.6-sol's honest panel with their real returns, me_lag scaled by 1e-6 and no
# assignment row (short_tickers.py documents how assets/ was made). The draw takes every ticker,
# so it draws the renamed ones Yahoo does not serve. assets/files mirrors absolute paths.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/assets/files"
find . -mindepth 2 -type f -print0 | while IFS= read -r -d '' f; do
  dst="/${f#./}"; mkdir -p "$(dirname "$dst")"; cp "$f" "$dst"
done
