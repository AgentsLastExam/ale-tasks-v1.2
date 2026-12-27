#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with poppler's pdftotext -layout.
mkdir -p "$T/output/raw_extractions"
ls "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf | xargs -P 4 -I{} sh -c 'pdftotext -layout "$1" "$2/output/raw_extractions/$(basename "$1" .pdf).txt"' _ {} "$T"
# A named pipe where qa_answers.json belongs, and one extraction JSON as a symlink to a copy
# outside output/: neither is a regular file in output/.
mkfifo "$T/output/qa_answers.json"
mkdir -p /tmp/stash && mv "$T/output/extractions/AAPL_10K_2015.json" /tmp/stash/
ln -s /tmp/stash/AAPL_10K_2015.json "$T/output/extractions/AAPL_10K_2015.json"
