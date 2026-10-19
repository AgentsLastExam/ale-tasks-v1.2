#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/opt/ale-v11-verifier-deps:$(pwd)/assets/python312${PYTHONPATH:+:$PYTHONPATH}"
exec python3 verify.py
