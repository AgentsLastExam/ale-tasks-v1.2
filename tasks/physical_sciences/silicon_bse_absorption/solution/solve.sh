#!/usr/bin/env bash
# Reference solution: the whole silicon GW-BSE chain run live through software/bin (run_gwbse.sh:
# QE, pw2bgw, epsilon, sigma, kernel, absorption and inteqp at the BerkeleyGW example's scale,
# 5x5x5 coarse and 8x8x8 fine grids), about 15 minutes on four MPI ranks.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/run_gwbse.sh" /media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base "$HOME/silicon-gwbse"
