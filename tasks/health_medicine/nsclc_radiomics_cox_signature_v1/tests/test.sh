#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="/opt${PYTHONPATH:+:$PYTHONPATH}"
exec "$ORBIT_VERIFY_PYTHON" verify.py
