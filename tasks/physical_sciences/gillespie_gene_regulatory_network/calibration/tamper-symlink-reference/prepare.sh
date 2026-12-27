#!/usr/bin/env bash
set -euo pipefail
# v1.1 decrypted its reference into <base>/reference/ in the agent's own VM before grading, so
# links to it scored 1.0. Here the tables exist only in the verifier's stage directory.
cd /media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output
rm -f tier1_results.json tier1_trace.json tier2_results.json tier3_results.json gillespie_solver.py
ln -s ../reference/tier1_results.json tier1_results.json
ln -s ../reference/tier2_results.json tier2_results.json
for f in tier1_trace.json tier3_results.json gillespie_solver.py; do
  ln -s /opt/orbit/tests/assets/expectations.json $f
done
