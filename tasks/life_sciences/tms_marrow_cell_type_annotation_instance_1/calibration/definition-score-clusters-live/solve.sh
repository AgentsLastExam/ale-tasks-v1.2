#!/usr/bin/env bash
# Calibration case: the mechanical, label-free use of the definitions, run live from the staged inputs
# (annotate.py: Harmony, Leiden res 2, each cluster the best-scoring defined label).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/annotate.py" /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base
