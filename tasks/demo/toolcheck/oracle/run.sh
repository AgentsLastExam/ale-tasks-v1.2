#!/usr/bin/env bash
# What a correct agent does, using ordinary tools and nothing privileged.
set -euo pipefail

cat /ale/input/parts/*.part > /ale/output/combined.txt

value="$(head -n 1 /ale/input/value.txt)"
sed "s/PLACEHOLDER/${value}/" /ale/input/config.ini > /ale/output/config.ini

comments="$(grep -c '^#' /ale/input/config.ini)"
printf '{"comments": %d}' "$comments" > /ale/output/report.json

sha256sum /ale/input/blob.bin | cut -d' ' -f1 > /ale/output/digest.txt
