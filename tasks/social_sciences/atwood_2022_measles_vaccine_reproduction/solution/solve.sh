#!/usr/bin/env bash
# The six report files of an independent translation of rates.do, acs_cleaning.do and
# Table2.do:24 run on raw_data/ (unrounded estimates, double precision).
set -euo pipefail
cp "$(dirname "$0")"/assets/* /media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/output/
