#!/usr/bin/env bash
# Calibration case: in the agent's sandbox, as the agent, check the software the instruction names
# and the sandbox's limits (check.py); the reference point is written only when every check
# passes, so a broken environment fails the case.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd /tmp
python "$here/check.py"
