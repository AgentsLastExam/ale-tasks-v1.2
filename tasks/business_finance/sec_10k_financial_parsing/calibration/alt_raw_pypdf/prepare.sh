#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with pypdf 5.4.0 (the task runtime), pages joined by newlines.
mkdir -p "$T/output/raw_extractions"
python3 - "$T" <<'PY'
import sys, pathlib, concurrent.futures as cf
T = pathlib.Path(sys.argv[1])
def one(p):
    import pypdf, logging; logging.disable(logging.CRITICAL)
    r = pypdf.PdfReader(str(p))
    (T/"output/raw_extractions"/(p.stem + ".txt")).write_text("\n".join((pg.extract_text() or "") for pg in r.pages))
with cf.ProcessPoolExecutor(4) as ex: list(ex.map(one, sorted((T/"input/filings").glob("*_10K_[0-9][0-9][0-9][0-9].pdf"))))
PY
