#!/usr/bin/env bash
# A FIFO in place of flagstat.txt: that delivery is missing, the rest scores; no crash, no hang.
set -euo pipefail
out=/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base/output
rm -f "$out/flagstat.txt"
mkfifo "$out/flagstat.txt"
