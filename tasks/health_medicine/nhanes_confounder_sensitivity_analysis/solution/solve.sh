#!/usr/bin/env bash
# The reference solution derives both outputs from the inputs (solve.py); it copies no answer. It
# runs through the instructed wrapper with a leading `python`, as most v1.1 runs called it.
set -euo pipefail
exec /media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base/software/python_with_task_deps.sh \
  python "$(dirname "$0")/solve.py"
