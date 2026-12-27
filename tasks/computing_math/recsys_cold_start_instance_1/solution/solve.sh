#!/usr/bin/env bash
# The reference solution fits the models on the visible history and writes the five files;
# it copies no answer. It runs through the task's two software scripts, as the instruction says.
set -euo pipefail
SOFTWARE=/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/software
"$SOFTWARE/setup_runtime_env.sh"
exec "$SOFTWARE/run_recommender_env.sh" "$(dirname "$0")/solve.py"
