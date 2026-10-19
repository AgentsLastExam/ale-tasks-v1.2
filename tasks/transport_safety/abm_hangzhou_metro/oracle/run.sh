#!/usr/bin/env bash
set -euo pipefail
base=/home/user/abm_hangzhou_metro/base
exec bash "$base/software/python_with_task_deps.sh" generate.py "$base/input" "$base/output"
