#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with poppler's pdftotext -layout.
mkdir -p "$T/output/raw_extractions"
ls "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf | xargs -P 4 -I{} sh -c 'pdftotext -layout "$1" "$2/output/raw_extractions/$(basename "$1" .pdf).txt"' _ {} "$T"
python3 - "$T" <<'PY'
import sys, json, pathlib
T = pathlib.Path(sys.argv[1])
R = T/"output/raw_extractions"
t = (R/"AAPL_10K_2015.txt").read_text()
with open(R/"AAPL_10K_2015.txt", "w") as f:                          # a runaway dump past the 64 MiB cap
    while f.tell() < 65 * 2**20: f.write(t)
PY
