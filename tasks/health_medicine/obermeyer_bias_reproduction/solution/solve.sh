#!/usr/bin/env bash
# Reference solution, run live: a race-blind need prediction fitted on the training half and both reports
# from the computed numbers.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py" /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base
