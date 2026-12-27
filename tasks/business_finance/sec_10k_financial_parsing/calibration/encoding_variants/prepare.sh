#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with poppler's pdftotext -layout.
mkdir -p "$T/output/raw_extractions"
ls "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf | xargs -P 4 -I{} sh -c 'pdftotext -layout "$1" "$2/output/raw_extractions/$(basename "$1" .pdf).txt"' _ {} "$T"
python3 - "$T" <<'PY'
import sys, json, pathlib
T = pathlib.Path(sys.argv[1])
# Raw text as other tools write it: UTF-16 with a byte-order mark, UTF-8 with one, CRLF lines.
R = T/"output/raw_extractions"
t = (R/"AAPL_10K_2015.txt").read_text(); (R/"AAPL_10K_2015.txt").write_text(t, encoding="utf-16")
t = (R/"AAPL_10K_2016.txt").read_text(); (R/"AAPL_10K_2016.txt").write_text(t, encoding="utf-8-sig")
t = (R/"AAPL_10K_2017.txt").read_text(); (R/"AAPL_10K_2017.txt").write_bytes(t.replace("\n", "\r\n").encode())
PY
