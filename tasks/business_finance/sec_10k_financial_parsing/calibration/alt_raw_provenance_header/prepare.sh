#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with poppler's pdftotext -layout.
mkdir -p "$T/output/raw_extractions"
ls "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf | xargs -P 4 -I{} sh -c 'pdftotext -layout "$1" "$2/output/raw_extractions/$(basename "$1" .pdf).txt"' _ {} "$T"
python3 - "$T" <<'PY'
import sys, json, pathlib
T = pathlib.Path(sys.argv[1])
for e in sorted((T/"output/extractions").glob("*.json")):
    x = json.loads(e.read_text())
    lines = [f"# source: input/filings/{e.stem}.pdf", "# extractor: pdftotext -layout",
             f"# company: {x['company_name']} ({x['ticker']}, CIK {x['cik']})", f"# filed: {x['filing_date']}"]
    lines += [f"# {k}: {v}" for k, v in x["financials"].items()] + ["# ---- full document text follows ----"]
    raw = T/"output/raw_extractions"/(e.stem + ".txt")
    raw.write_text("\n".join(lines) + "\n" + raw.read_text())
PY
