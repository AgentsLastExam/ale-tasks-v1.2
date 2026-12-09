#!/usr/bin/env bash
# Reference solution: open the slide with the staged helper, as the agent would, check that the
# chosen point lies in tissue, and write it (see solve.py).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/solve.py"
