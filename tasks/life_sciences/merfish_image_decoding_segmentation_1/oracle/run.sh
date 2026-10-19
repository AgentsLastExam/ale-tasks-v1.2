#!/usr/bin/env bash
set -euo pipefail
out=/home/user/merfish_image_decoding_segmentation_1/base/output
mkdir -p "$out"
cp assets/decoded_transcripts.csv assets/segmentation.tiff assets/cell_by_gene.csv assets/quality_metrics.json "$out/"
