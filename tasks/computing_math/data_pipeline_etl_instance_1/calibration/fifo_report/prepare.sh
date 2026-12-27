#!/usr/bin/env bash
set -euo pipefail
O=/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base/output
rm -f "$O/data_quality_report.json"
mkfifo "$O/data_quality_report.json"
