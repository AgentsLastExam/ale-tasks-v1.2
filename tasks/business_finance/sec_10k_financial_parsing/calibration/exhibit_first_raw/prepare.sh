#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: the full text of every 10-K with pdftotext -layout; for the eight filings with an
# Exhibit 13, the exhibit's text comes first, then a form feed, then the 10-K's text.
mkdir -p "$T/output/raw_extractions"
ls "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf | xargs -P 4 -I{} sh -c 'pdftotext -layout "$1" "$2/output/raw_extractions/$(basename "$1" .pdf).txt"' _ {} "$T"
for ex in "$T"/input/filings/*_EX13.pdf; do
  out="$T/output/raw_extractions/$(basename "$ex" _EX13.pdf).txt"
  { pdftotext -layout "$ex" -; printf '\f'; cat "$out"; } > "$out.tmp"
  mv "$out.tmp" "$out"
done
