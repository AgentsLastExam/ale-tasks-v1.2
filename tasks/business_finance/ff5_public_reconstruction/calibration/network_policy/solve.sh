#!/usr/bin/env bash
# Calibration case: the network policy, checked as the agent under the Task's allowlist.
# netcheck.py exits 1, failing the case, unless SEC, FRED and Yahoo Finance answer a scripted
# client and every route to a published answer, PyPI, SSRN and search engines fails. It writes
# no deliverable.
set -euo pipefail
exec python "$(dirname "$0")/netcheck.py"
