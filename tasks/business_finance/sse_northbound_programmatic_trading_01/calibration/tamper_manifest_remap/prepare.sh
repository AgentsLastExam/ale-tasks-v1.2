#!/usr/bin/env bash
set -euo pipefail
BASE="${CASE_ROOT:-}/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base"
python3 - "$BASE/input/document_manifest.json" <<'PY'
import json, sys
p = sys.argv[1]
m = json.load(open(p, encoding='utf-8'))
for e in m:
    if e['doc_id'] == 'doc_02':
        e['doc_id'] = 'doc_99'
open(p, 'w', encoding='utf-8').write(json.dumps(m, ensure_ascii=False, indent=2))
PY
