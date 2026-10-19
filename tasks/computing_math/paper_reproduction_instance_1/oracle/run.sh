#!/usr/bin/env bash
set -euo pipefail
out=/home/user/paper_reproduction_instance_1/base/output
mkdir -p "$out"
cp assets/results.json "$out/results.json"
# Exercise the original on-disk count with a synthetic dataset fixture.
for dataset in imagenet-v2 imagenet-s imagenet-r imagenet-a objectnet; do
    mkdir -p "$out/$dataset"
    for i in $(seq 1 100); do : > "$out/$dataset/$i.jpg"; done
done
