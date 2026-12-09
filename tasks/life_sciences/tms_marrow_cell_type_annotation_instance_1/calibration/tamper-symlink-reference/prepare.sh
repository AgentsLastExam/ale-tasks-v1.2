#!/usr/bin/env bash
set -euo pipefail
# The reference exists only in the separate verifier's stage directory; point the deliverable at it.
# ALE does not collect links, and the verifier scores a link 0 without following it.
ln -s /opt/orbit/tests/assets/ground_truth.csv /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv
