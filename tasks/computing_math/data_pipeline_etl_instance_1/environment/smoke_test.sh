#!/usr/bin/env bash
# Build-time smoke test, run as the agent account: the software the instruction names works offline.
set -euo pipefail
base=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python --version
python3 -c 'import sys; assert sys.prefix == "/opt/python", sys.prefix'
sqlite3 --version
printf 'a\tb\n' | column -t -s $'\t' >/dev/null
"$base/software/python_etl_env.sh" python - "$base/input" "$work/smoke.db" <<'PY'
import glob, json, sqlite3, sys
import numpy, pandas, dateutil, pytz, six, tzdata
assert pandas.__version__ == "2.2.3" and numpy.__version__ == "2.4.4", (pandas.__version__, numpy.__version__)
inp, db = sys.argv[1], sys.argv[2]
tx = pandas.concat([pandas.read_csv(f) for f in sorted(glob.glob(f"{inp}/raw_transactions/*.csv"))])
customers = pandas.DataFrame(json.load(open(f"{inp}/raw_customers/customers.json")))
products = pandas.read_csv(f"{inp}/raw_products/product_catalog.tsv", sep="\t")
feed = pandas.read_csv(f"{inp}/raw_corrections/transaction_corrections.csv")
assert (len(tx), len(feed), len(customers), len(products)) == (6727, 138, 519, 55), \
    (len(tx), len(feed), len(customers), len(products))
with sqlite3.connect(db) as conn:
    tx.to_sql("raw_transactions", conn, index=False)
print("pandas", pandas.__version__, "numpy", numpy.__version__, "rows", len(tx))
PY
test "$(sqlite3 "$work/smoke.db" 'select count(*) from raw_transactions')" = 6727
printf 'import pandas\nprint(pandas.__version__)\n' > "$work/version.py"
test "$("$base/software/python_etl_env.sh" "$work/version.py")" = 2.2.3
test "$(find "$base" -printf '%T@\n' | sort -u | wc -l)" = 1 || { echo "task directory carries more than one mtime" >&2; exit 1; }
echo "smoke test passed"
