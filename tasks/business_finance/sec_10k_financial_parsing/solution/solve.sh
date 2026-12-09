#!/usr/bin/env bash
# The reference solution extracts every filing with pdfplumber (extract.py); it copies no answer.
set -euo pipefail
exec python "$(dirname "$0")/extract.py"
