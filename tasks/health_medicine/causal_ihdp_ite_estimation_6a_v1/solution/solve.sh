#!/usr/bin/env bash
# Reference solution: install output/predict.sh and its helper, then check it on the dummy test as
# an agent would (the verifier deletes these outputs and reruns predict.sh on the hidden test).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
task=/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base
install -m 0755 "$here/predict.sh" "$task/output/predict.sh"
install -m 0644 "$here/ite_solver.py" "$task/output/ite_solver.py"
cd "$task"
software/python_with_task_deps.sh -c "import sys, numpy, pandas, scipy, sklearn, joblib; print(sys.version.split()[0], numpy.__version__, pandas.__version__, scipy.__version__, sklearn.__version__, joblib.__version__)"
bash output/predict.sh input/dummy_test output/output.csv
head -3 output/output.csv && ls -l output/artifacts
