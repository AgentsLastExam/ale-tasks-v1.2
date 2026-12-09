#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with pdfminer.six 20250506 (the task runtime), its
# default layout analysis.
mkdir -p "$T/output/raw_extractions"
python3 - "$T" <<'PY'
import sys, pathlib, concurrent.futures as cf
T = pathlib.Path(sys.argv[1])
def one(p):
    import logging; logging.disable(logging.CRITICAL)
    from pdfminer.high_level import extract_text
    (T/"output/raw_extractions"/(p.stem + ".txt")).write_text(extract_text(str(p)))
with cf.ProcessPoolExecutor(4) as ex: list(ex.map(one, sorted((T/"input/filings").glob("*_10K_[0-9][0-9][0-9][0-9].pdf"))))
PY
