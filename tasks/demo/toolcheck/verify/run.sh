#!/usr/bin/env bash
# Score each capability from what is on disk, never from what the agent said it did.
set -euo pipefail

python3 /opt/ale/verify/score.py
