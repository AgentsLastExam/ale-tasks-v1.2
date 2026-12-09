#!/usr/bin/env bash
# The deliverable is a FIFO with no writer; v1.1's open() blocked on it until its 60 s timeout.
set -euo pipefail
O=/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output
rm -f "$O/Final_Output.csv"
mkfifo "$O/Final_Output.csv"
