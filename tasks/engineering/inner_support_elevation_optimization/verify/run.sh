#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/opt/ale-v11-verifier-deps:$(pwd)/assets/python312${PYTHONPATH:+:$PYTHONPATH}"
exec "${ALE_VERIFY_PYTHON:?ALE did not select a verifier Python}" verify.py
