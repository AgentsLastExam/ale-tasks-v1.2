#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with poppler's pdftotext -layout.
mkdir -p "$T/output/raw_extractions"
ls "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf | xargs -P 4 -I{} sh -c 'pdftotext -layout "$1" "$2/output/raw_extractions/$(basename "$1" .pdf).txt"' _ {} "$T"
python3 - "$T" <<'PY'
import sys, json, pathlib
T = pathlib.Path(sys.argv[1])
import re
H = re.compile(r"consolidated\s+(balance\s+sheets?|statements?\s+of\s+(income|operations|earnings|financial\s+position))", re.I)
for raw in sorted((T/"output/raw_extractions").glob("*.txt")):
    pages = raw.read_text().split("\f")
    keep = [p for p in pages if H.search(p) and re.search(r"\d{1,3},\d{3}", p)]
    raw.write_text("\f".join(keep) if keep else pages[0])
PY
