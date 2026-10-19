#!/usr/bin/env bash
set -euo pipefail
output=/home/user/digital_marketing_audience_segmentation_1/base/output
mkdir -p "$output"
cp assets/{segment_definition.json,audience_roster.csv,overlap_report.tsv} "$output/"
