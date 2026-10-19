#!/usr/bin/env bash
set -euo pipefail
output=/home/user/data_pipeline_etl_instance_1/base/output
mkdir -p "$output"
cp assets/{warehouse.db,data_quality_report.json,warehouse_summary.json} "$output/"
