#!/usr/bin/env bash
set -euo pipefail
O=/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/output
python3 - "$O/warehouse_summary.json" <<'PY'
import sys
path = sys.argv[1]
text = open(path).read()
open(path, "w").write(text + " " * (9 << 20) + "\n")
PY
