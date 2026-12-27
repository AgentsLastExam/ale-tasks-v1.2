#!/usr/bin/env bash
# An independent implementation run live: SQLite with the definitions as written (solve.py).
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
