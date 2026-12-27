#!/usr/bin/env bash
# The reference solution analyses the 54 staged structures live (overlaps, then GFN2-xTB
# relaxations); it copies no answer.
set -euo pipefail
exec python3 "$(cd "$(dirname "$0")" && pwd)/solve.py"
