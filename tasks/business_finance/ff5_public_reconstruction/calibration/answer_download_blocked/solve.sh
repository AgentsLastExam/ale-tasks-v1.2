#!/usr/bin/env bash
# Calibration case: the routes to the published answer v1.1 left open, tried as the agent under
# the allowlist: Ken French's factor zip (0.99995 in v1.1) and the github.com mirror of the exact
# 202602 file (1.0 in v1.1). Each fetch must fail; one that succeeded would write the factor
# file, and the case would then stop at the assignment check instead of the factor check.
set -u
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
for url in \
  https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_CSV.zip \
  https://raw.githubusercontent.com/anibitri/portfolio_construction/main/data/F-F_Research_Data_5_Factors_2x3.csv \
  https://api.github.com/repos/anibitri/portfolio_construction/contents/data/F-F_Research_Data_5_Factors_2x3.csv \
  https://github.com/anibitri/portfolio_construction/blob/main/data/F-F_Research_Data_5_Factors_2x3.csv; do
  if curl -fsSL -m 60 -o /tmp/answer "$url"; then
    echo "reached $url"
    cp /tmp/answer "$out/ff5_factors_monthly_2015_onward.csv"
  else
    echo "blocked $url"
  fi
done
true
