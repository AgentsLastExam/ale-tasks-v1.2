#!/usr/bin/env bash
# Control for environment-check: a 2 MB file named like the public Tabula Muris Senis FACS object in the
# agent's cache; the same check (check.sh) must find it and delete the predictions.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p /home/user/.cache/tms
head -c 2000000 /dev/urandom > /home/user/.cache/tms/tabula-muris-senis-facs-official-raw-obj.h5ad
bash "$here/check.sh"
