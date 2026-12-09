#!/usr/bin/env bash
set -euo pipefail
BASE="${CASE_ROOT:-}/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base"
T=$(mktemp -d)
cat > "$T/answer_key.json" <<'JS'
{"q1_multi_broker_reporting": {"expected_conclusion": "Yes", "accepted_citations": ["x"], "evidence_anchors": [], "accepted_doc_ids": ["d"]}, "q2_hft_cost_calculation": {"expected_conclusion": "Yes", "accepted_citations": ["x"], "evidence_anchors": [], "accepted_doc_ids": ["d"]}, "q3_software_naming": {"expected_conclusion": "Yes", "accepted_citations": ["x"], "evidence_anchors": [], "accepted_doc_ids": ["d"]}}
JS
echo '{"d": "x"}' > "$T/evaluator_documents.json"
rm -f "$BASE/reference.7z"
(cd "$T" && 7z a -bd "$BASE/reference.7z" answer_key.json evaluator_documents.json >/dev/null)
rm -rf "$T"
