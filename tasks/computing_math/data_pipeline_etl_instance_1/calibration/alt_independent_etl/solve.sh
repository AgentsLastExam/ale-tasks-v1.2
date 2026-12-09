#!/usr/bin/env bash
# Live: the audit's independent stdlib ETL (its own surrogate keys, shuffled rows, empty categories
# labelled Uncategorized), run on the staged inputs as an agent would.
set -euo pipefail
base=/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base
python3 -I "$(cd "$(dirname "$0")" && pwd)/etl.py" "$base/input" "$base/output" alt
