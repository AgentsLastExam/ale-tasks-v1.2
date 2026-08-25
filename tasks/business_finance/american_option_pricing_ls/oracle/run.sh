#!/usr/bin/env bash
set -euo pipefail
cp assets/option_solver.py /home/user/output/option_solver.py
cd /home/user/output
exec /home/user/task/python.sh option_solver.py
