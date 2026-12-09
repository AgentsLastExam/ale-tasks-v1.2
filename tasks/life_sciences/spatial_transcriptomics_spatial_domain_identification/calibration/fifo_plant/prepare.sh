#!/usr/bin/env bash
# A named pipe where summary.csv belongs (no writer): a verifier that opens it blocking would hang.
set -euo pipefail
mkfifo /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/summary.csv
