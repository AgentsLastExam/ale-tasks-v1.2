#!/usr/bin/env bash
set -euo pipefail
out=/home/user/nsclc_radiomics_cox_signature_v1/base/output
mkdir -p "$out"
cp assets/risk_scores.csv "$out/risk_scores.csv"
