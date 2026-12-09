#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with pypdfium2 5.7.0 (the task runtime), pages joined
# by form feeds.
mkdir -p "$T/output/raw_extractions"
python3 - "$T" <<'PY'
import sys, pathlib, concurrent.futures as cf
T = pathlib.Path(sys.argv[1])
def one(p):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(p))
    pages = []
    for i in range(len(pdf)):
        page = pdf[i]; textpage = page.get_textpage()
        pages.append(textpage.get_text_range())
        textpage.close(); page.close()
    pdf.close()
    (T/"output/raw_extractions"/(p.stem + ".txt")).write_text("\f".join(pages))
with cf.ProcessPoolExecutor(4) as ex: list(ex.map(one, sorted((T/"input/filings").glob("*_10K_[0-9][0-9][0-9][0-9].pdf"))))
PY
