#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
D="$BASE/output/imagenet-r"
mkdir -p "$D/src/n01443537"
for i in $(seq -w 0 149); do printf '\xff\xd8\xff\xe0fakejpeg\xff\xd9' > "$D/src/n01443537/$i.jpg"; done
tar -C "$D/src" -cf "$D/imagenet-r.tar" n01443537
rm -rf "$D/src"
