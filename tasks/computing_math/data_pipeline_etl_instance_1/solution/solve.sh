#!/usr/bin/env bash
# The reference solution runs the ETL live on the staged inputs, through the staged wrapper; it
# copies no answer.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base
exec "$base/software/python_etl_env.sh" python "$(cd "$(dirname "$0")" && pwd)/etl.py"
