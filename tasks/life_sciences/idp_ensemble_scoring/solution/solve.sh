#!/usr/bin/env bash
# The reference solution computes the whole contract live on the staged inputs (about two hours
# on the 16 CPUs) with /opt/idp-py37; it copies no answer. See solve.py.
set -euo pipefail
exec /opt/idp-py37/bin/python -B "$(cd "$(dirname "$0")" && pwd)/solve.py"
