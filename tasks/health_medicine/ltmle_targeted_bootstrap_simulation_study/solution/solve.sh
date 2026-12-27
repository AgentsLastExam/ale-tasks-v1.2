#!/usr/bin/env bash
# Reference solution: the six pipeline scripts (02, 03, 05, 06, 06b reconstructed from v1.1's
# atlas-alpha low run, which reproduce v1.1's public and hidden references exactly; 04 with a
# report writer that discusses every topic the contract lists from the run's own numbers), run on
# the public plan as the instruction says (about 8 minutes on 4 CPUs).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output
install -m 0644 "$here"/scripts/0*.R "$out"/
cd "$out"
/opt/R/4.3.2/bin/Rscript 05_run_full_simulation_longitudinal.R
/opt/R/4.3.2/bin/Rscript -e 'source("06_analyze_part2_results_longitudinal.R"); analyze_part2_results_longitudinal(output_dir = ".")'
/opt/R/4.3.2/bin/Rscript -e 'source("06b_analyze_by_sample_size.R"); summary_df <- read.csv("summary.csv", stringsAsFactors = FALSE); grouped <- analyze_results_by_sample_size(summary_df); stopifnot(length(grouped) >= 1L); str(grouped, max.level = 1)'
ls -l "$out"
