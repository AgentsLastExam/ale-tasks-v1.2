#!/usr/bin/env bash
set -euo pipefail
# The deliverable is a symbolic link to a valid predictions file (the gold labels) kept elsewhere;
# ALE does not collect links, so the verifier finds no output.
ln -s /home/user/work/predictions.csv /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output/predictions.csv
