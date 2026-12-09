#!/usr/bin/env bash
# Separate verification on the Task's image: verify.py reruns the delivered namelist with the
# verifier's own GLM, libraries and forcing (assets/) as an unprivileged account; see verify.py.
set -euo pipefail
exec "$ORBIT_VERIFY_PYTHON" verify.py
