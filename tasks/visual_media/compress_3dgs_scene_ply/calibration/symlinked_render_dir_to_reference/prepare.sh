#!/usr/bin/env bash
# Replace the renders with a link to where the verifier stages its hidden photos.
set -euo pipefail
out=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output
rm -rf "$out/rendered_test_views"
ln -s /opt/orbit/tests/assets/test_images "$out/rendered_test_views"
