#!/usr/bin/env bash
# The reference solution codes every post by the codebook (solve.py) from the corrected reference.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
exec python "$here/solve.py" "$here/assets/codes.json"
