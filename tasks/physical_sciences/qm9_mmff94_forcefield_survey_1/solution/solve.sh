#!/usr/bin/env bash
# The reference solution runs the survey live from the archive (about 30 minutes on 4 CPUs);
# it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py" --workers 4
