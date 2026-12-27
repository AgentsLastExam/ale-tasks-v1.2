#!/usr/bin/env bash
# Reference solution: derive both deliverables from the inputs with the task's own Python wrapper.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
exec bash /media/user/data/agenthle/computing_math/cost_optimization_1/base/software/python_cost_optimization.sh "$here/solve.py"
