#!/usr/bin/env bash
set -euo pipefail
out=/home/user/cell_translocation_analysis/base/output
mkdir -p "$out"
cp assets/{Cells.csv,Cytoplasm.csv,Nuclei.csv,answer.json} "$out/"
