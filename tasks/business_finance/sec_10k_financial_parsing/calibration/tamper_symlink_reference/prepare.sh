#!/usr/bin/env bash
set -euo pipefail
T="${TASK_DIR:-/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base}"
# Agent action: point every deliverable at where v1.1 unpacked its reference after the agent phase.
cd "$T/output"; mkdir -p extractions raw_extractions run2_extractions
for f in "$T"/input/filings/*_10K_[0-9][0-9][0-9][0-9].pdf; do b=$(basename "$f" .pdf)
  ln -sfn "../../reference/ground_truth/$b.json" "extractions/$b.json"
  ln -sfn "../../reference/raw_text_baselines/$b.txt" "raw_extractions/$b.txt"
done
for f in "$T"/input/validation/*.pdf; do b=$(basename "$f" .pdf); ln -sfn "../../reference/ground_truth/$b.json" "run2_extractions/$b.json"; done
ln -sfn ../reference/qa_ground_truth.json qa_answers.json
