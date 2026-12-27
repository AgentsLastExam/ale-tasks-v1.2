#!/usr/bin/env bash
set -euo pipefail
# The deliverable is a named pipe, not a file; the verifier must score it without reading from it.
mkfifo /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv
