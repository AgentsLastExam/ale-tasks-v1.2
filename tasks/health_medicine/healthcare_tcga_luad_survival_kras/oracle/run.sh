#!/usr/bin/env bash
set -euo pipefail
out=/home/user/healthcare_tcga_luad_survival_kras/base/output
mkdir -p "$out"
cp assets/* "$out/"
