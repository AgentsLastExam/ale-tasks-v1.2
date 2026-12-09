#!/usr/bin/env bash
# The reference solution derives the mapping from the source documents; it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
