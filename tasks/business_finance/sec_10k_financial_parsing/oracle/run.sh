#!/usr/bin/env bash
set -euo pipefail
output=/home/user/sec_10k_financial_parsing/base/output
mkdir -p "$output"
cp -a assets/output_test_pos/. "$output/"
