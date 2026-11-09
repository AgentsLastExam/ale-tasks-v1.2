#!/usr/bin/env bash
# What a correct agent does, using ordinary tools and nothing privileged.
set -euo pipefail

cat /home/user/input/parts/*.part > /home/user/output/combined.txt

value="$(head -n 1 /home/user/input/value.txt)"
sed "s/PLACEHOLDER/${value}/" /home/user/input/config.ini > /home/user/output/config.ini

comments="$(grep -c '^#' /home/user/input/config.ini)"
printf '{"comments": %d}' "$comments" > /home/user/output/report.json

sha256sum /home/user/input/blob.bin | cut -d' ' -f1 > /home/user/output/digest.txt
