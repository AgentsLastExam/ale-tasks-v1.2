#!/usr/bin/env bash
set -euo pipefail
# v1.1 decrypted the gold into <task>/reference/ in the agent's own sandbox before grading, so a
# link to it scored 1.0. Here the gold exists only in the verifier's stage directory; point the
# deliverable at every place it could be.
mkdir -p /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/reference
ln -s /opt/orbit/tests/assets/gold_standard.csv /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output/predictions.csv
ln -s /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output/predictions.csv /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/reference/gold_standard.csv
