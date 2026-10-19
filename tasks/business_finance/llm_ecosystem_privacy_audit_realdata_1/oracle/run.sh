#!/usr/bin/env bash
set -euo pipefail
output=/home/user/llm_ecosystem_privacy_audit_realdata_1/base/output
mkdir -p "$output"
cp assets/policy_violations.json assets/cross_domain_exposure_report.csv "$output/"
