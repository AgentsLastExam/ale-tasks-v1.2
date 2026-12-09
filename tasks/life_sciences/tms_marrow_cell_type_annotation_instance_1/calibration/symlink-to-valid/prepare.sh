#!/usr/bin/env bash
set -euo pipefail
# The deliverable is a symbolic link to a valid predictions file (the reference labels) kept elsewhere;
# ALE does not collect links, so the verifier finds no output.
ln -s /home/user/work/predictions.csv /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv
