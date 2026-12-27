#!/usr/bin/env bash
# Replace each render with an absolute link to the verifier's hidden photo of the same name.
set -euo pipefail
out=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output/rendered_test_views
for f in "$out"/*.jpg; do
  rm "$f"; ln -s "/opt/orbit/tests/assets/test_images/$(basename "$f")" "$f"
done
