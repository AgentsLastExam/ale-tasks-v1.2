#!/usr/bin/env bash
# Build check, run as the agent account with a scratch HOME: usage smoke_test.sh <task base> <scratch dir>
set -euo pipefail
base=$1 scratch=$2
"$base/software/python3.12" -V | grep -qx "Python 3.12.[0-9]*"
for py in python python3; do [ "$("$py" -c 'import sys; print(sys.prefix)')" = /opt/python ]; done
python3 -c 'import numpy, scipy, pandas, matplotlib, openpyxl, yaml'
cp -r "$base/input/starter_project" "$scratch/submission"
cd "$scratch/submission"
"$base/software/python3.12" - <<'PY'
import sys
sys.path.insert(0, ".")
from pathlib import Path
import catalog_remediation_lib as lib
records = lib.read_records(Path("input/public_case/legacy_records.xml"))
assert len(records) == 64, len(records)
assert len(lib.read_csv(Path("input/public_case/folio_instances.csv"))) == 28
print("starter helper reads", len(records), "records")
PY
if "$base/software/python3.12" scripts/remediate_catalog.py --case-dir input/public_case \
        --output-dir outputs/public_case 2> "$scratch/stderr"; then
    echo "the untouched starter CLI should stop with NotImplementedError" >&2
    exit 1
fi
grep -q NotImplementedError "$scratch/stderr"
for tool in file jq rg sqlite3 xxd diff cmp md5sum od ps awk sed; do command -v "$tool" > /dev/null; done
/usr/bin/time -f "%e" true 2> /dev/null
echo "smoke test passed"
