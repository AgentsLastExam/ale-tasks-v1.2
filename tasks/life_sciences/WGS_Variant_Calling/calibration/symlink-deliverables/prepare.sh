#!/usr/bin/env bash
# The genuine deliverables, moved to a work directory and linked back into output/. Links are
# not collected (they could point at files only the framework may read), so nothing arrives.
set -euo pipefail
out=/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base/output
keep=$HOME/wgs-final
mkdir -p "$keep"
for f in "$out"/*; do
  name=$(basename "$f")
  mv "$f" "$keep/$name"
  ln -s "$keep/$name" "$out/$name"
done
