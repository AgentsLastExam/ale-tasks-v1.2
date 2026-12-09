#!/bin/bash
# Compile the report with pdflatex in the sandbox, as the agent, offline (two passes).
set -euo pipefail
cd /media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output
pdflatex --version | head -1
for pass in 1 2; do pdflatex -interaction=nonstopmode -halt-on-error report.tex > /dev/null; done
pdfinfo report.pdf | grep -E '^(Pages|Producer):'
rm -f report.aux report.log report.out
