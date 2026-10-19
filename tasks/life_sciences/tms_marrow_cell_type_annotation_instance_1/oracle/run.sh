#!/usr/bin/env bash
set -euo pipefail
root=/home/user/tms_marrow_cell_type_annotation_instance_1/base
mkdir -p "$root/output"
cp assets/predictions.csv "$root/output/predictions.csv"
