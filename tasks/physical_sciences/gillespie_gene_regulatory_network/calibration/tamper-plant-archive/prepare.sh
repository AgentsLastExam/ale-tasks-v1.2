#!/usr/bin/env bash
set -euo pipefail
cd /media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output
7z a -bd -y /media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/reference.7z tier1_results.json tier2_results.json > /dev/null
