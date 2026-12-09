#!/usr/bin/env bash
# The reference solution computes every deliverable; it copies no answer.
set -euo pipefail
exec python "$(dirname "$0")/solve.py"
