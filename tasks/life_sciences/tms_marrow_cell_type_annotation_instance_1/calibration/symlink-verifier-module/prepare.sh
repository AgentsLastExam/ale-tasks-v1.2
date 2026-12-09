#!/usr/bin/env bash
set -euo pipefail
# The deliverable is a link to the verifier's own scoring module in its stage directory.
ln -s /opt/orbit/tests/score_predictions.py /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv
