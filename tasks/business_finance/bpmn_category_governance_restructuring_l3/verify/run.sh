#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/opt/ale-v11-verifier-deps${PYTHONPATH:+:$PYTHONPATH}"
exec python3 verify.py
