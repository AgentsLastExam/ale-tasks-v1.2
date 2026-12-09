#!/usr/bin/env bash
# Calibration case: check the agent's environment from inside the Sandbox, as the agent and under
# the Task's network policy (check.py), and deliver nothing; a failed check fails the case.
set -euo pipefail
exec python3 "$(dirname "$0")/check.py"
