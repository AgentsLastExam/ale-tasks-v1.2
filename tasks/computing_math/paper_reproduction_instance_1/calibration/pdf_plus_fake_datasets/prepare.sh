#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
OUT="$BASE/output"
for d in imagenet-v2 imagenet-sketch imagenet-r imagenet-a objectnet; do
  mkdir -p "$OUT/datasets/$d"
  for i in $(seq -w 0 99); do : > "$OUT/datasets/$d/$i.jpg"; done
done
