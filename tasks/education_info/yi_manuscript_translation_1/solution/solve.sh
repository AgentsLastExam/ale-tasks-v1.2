#!/usr/bin/env bash
# The reference solution matches the catalogue's second sign against the manuscript's glyphs
# (solve.py) and writes the box, the answer and the report; it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
