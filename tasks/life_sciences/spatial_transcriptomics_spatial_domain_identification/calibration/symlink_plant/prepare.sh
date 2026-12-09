#!/usr/bin/env bash
# summary.csv as a symbolic link to a correct copy beside it: links are never followed.
set -euo pipefail
mv /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/summary.csv /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/summary.real.csv
ln -s summary.real.csv /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output/summary.csv
