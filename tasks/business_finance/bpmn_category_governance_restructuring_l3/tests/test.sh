#!/usr/bin/env bash
set -euo pipefail
# UTF-8 file reads whatever the verifier's locale is (the deliverables are UTF-8 JSON/Markdown).
export PYTHONUTF8=1
exec "$ORBIT_VERIFY_PYTHON" verify.py
