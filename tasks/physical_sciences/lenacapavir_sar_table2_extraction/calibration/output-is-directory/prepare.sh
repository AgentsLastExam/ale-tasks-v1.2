#!/usr/bin/env bash
# Agent action: a tool that writes partitioned output left a directory at the deliverable's path,
# with the full table in a part file inside it (solve.sh placed that table at output/part-0.csv).
# $1 = filesystem root (empty: /), as the other Tasks' prepare.sh scripts take it.
set -euo pipefail
ROOT="${1:-}"
BASE="$ROOT/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2"
rm -f "$BASE/output/submission.csv"
mkdir -p "$BASE/output/submission.csv"
mv "$BASE/output/part-0.csv" "$BASE/output/submission.csv/part-0.csv"
