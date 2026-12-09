#!/usr/bin/env bash
# The reference solution reproduces Table 2 and Table 11's VLM and VM groups live from the shipped
# cache: it unpacks codebase.zip, loads ICML_dict_result_metric_dict with PyTorch, splits the
# models with main.py's VLM_filter_list and runs the codebase's own compute_correlation
# (draw_plot.py: Pearson on min-max-scaled values, R^2 from a statsmodels OLS fit). It copies no
# answer.
set -euo pipefail
exec python "$(dirname "$0")/solve.py"
