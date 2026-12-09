#!/usr/bin/env bash
# The reference solution derives the answer live (firtool, then Yosys proofs); it copies no answer.
set -euo pipefail
exec python3 "$(dirname "$0")/solve.py"
