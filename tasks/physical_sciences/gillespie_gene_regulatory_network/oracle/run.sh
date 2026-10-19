#!/usr/bin/env bash
set -euo pipefail
output=/home/user/gillespie_gene_regulatory_network/base/output
mkdir -p "$output"
cp assets/{gillespie_solver.py,tier1_results.json,tier2_results.json,tier3_results.json} "$output/"
