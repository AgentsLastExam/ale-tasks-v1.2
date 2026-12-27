#!/usr/bin/env bash
# The v1.1 reference holds the three finished outputs and no program that makes them, so
# the oracle writes them where the agent writes its own. The CSV is the reference file; the TSV is
# recomputed from experiment_results_raw.csv with the instruction's methods (v1.1's used pooled
# standard errors for the confidence intervals, which the instruction excludes). The report is
# the reference report with its Markdown bold removed and a space put
# between each number and "pp": v1.1's report judge fails verification when the model quotes
# a line without its markup, or quotes a number glued to its unit, and those two forms of the
# reference made that happen in about one judge call in five.
set -euo pipefail

output=/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base/output
mkdir -p "$output"
cp assets/randomization_assignment.csv assets/experiment_results.tsv assets/experiment_report.md \
  "$output/"
