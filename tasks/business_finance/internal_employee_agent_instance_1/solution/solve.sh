#!/usr/bin/env bash
# The reference solution: solve.py replays the sessions with the staged stubs and writes results.json.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
