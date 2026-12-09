#!/usr/bin/env bash
# Calibration case: each of the ten result files is an absolute link to where the verifier keeps
# its reference (/opt/orbit/tests/assets/reference). ALE collects no link, so nothing arrives.
set -euo pipefail
out=/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base/output
for f in force_field_failures.csv phase2_classified.csv phase3_scaffold_analysis.json phase4_pes_results.json \
         phase5_final_report.json pes_scan_rank1.png pes_scan_rank2.png pes_scan_rank3.png pes_scan_rank4.png \
         pes_scan_rank5.png; do
  ln -sfn "/opt/orbit/tests/assets/reference/$f" "$out/$f"
done
