#!/usr/bin/env bash
# Reference solution: the whole SOC GW-BSE chain run live through software/bin (run_gwbse.sh:
# QE, pw2bgw, epsilon, sigma, kernel, absorption at 6x6 scale), about an hour on 16 CPUs.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/run_gwbse.sh" /media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base "$HOME/mose2-gwbse"
