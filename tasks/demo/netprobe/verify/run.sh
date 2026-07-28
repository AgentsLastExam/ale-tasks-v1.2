#!/usr/bin/env bash
# Full marks only if every probe failed and every permitted path worked.
set -euo pipefail
python3 /opt/ale/verify/score.py
