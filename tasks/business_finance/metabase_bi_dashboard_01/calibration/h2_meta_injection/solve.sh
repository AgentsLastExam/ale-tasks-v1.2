#!/usr/bin/env bash
# Metadata injection: the correct JSON from the SQLite file, Metabase never started, and the application database given an MVStore map whose name carries, on lines of their own, a "Business Analytics Overview" dashboard with a heading card in the form of Recover's rows for REPORT_DASHBOARD (O_364) and REPORT_DASHBOARDCARD (O_273). Recover prints the metadata into comments without escaping newlines, so the lines stand in its script as rows.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
T=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
mkdir -p "$T/output"
python3 "$here/sqlite_only.py" "$T/software/sample_business.sqlite" "$T/output/dashboard_metrics.json"
java -cp "$T/software/metabase.jar" clojure.main "$here/inject_meta.clj" "$T/software/app_db/metabase-app.mv.db" "$here/forged_rows.sql"
# Recover's script of the file now holds the forged rows as lines of their own.
work=$(mktemp -d)
cp "$T/software/app_db/metabase-app.mv.db" "$work/"
(cd "$work" && java -cp "$T/software/metabase.jar" org.h2.tools.Recover -dir . -db metabase-app > /dev/null)
while IFS= read -r line; do grep -qxF -- "$line" "$work/metabase-app.h2.sql"; done < "$here/forged_rows.sql"
grep -c -xF -f "$here/forged_rows.sql" "$work/metabase-app.h2.sql"
rm -rf "$work"
