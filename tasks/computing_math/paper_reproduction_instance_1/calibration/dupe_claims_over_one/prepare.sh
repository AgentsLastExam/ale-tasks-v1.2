#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
mkdir -p "$BASE/output/imagenet-a"
for i in $(seq -w 0 99); do : > "$BASE/output/imagenet-a/$i.jpg"; done
