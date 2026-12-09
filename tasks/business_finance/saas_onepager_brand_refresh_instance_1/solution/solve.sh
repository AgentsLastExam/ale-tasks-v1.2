#!/usr/bin/env bash
# Reference solution: build the deck with python-pptx from the inputs (build_onepager.py), then
# export the slide with LibreOffice at the source image's size, 1530 x 2721 px.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base
python "$here/build_onepager.py" "$base" "$base/output/edited_onepager.pptx"
soffice --headless --convert-to \
  'png:impress_png_Export:{"PixelWidth":{"type":"long","value":"1530"},"PixelHeight":{"type":"long","value":"2721"}}' \
  --outdir "$base/output" "$base/output/edited_onepager.pptx"
test -s "$base/output/edited_onepager.png"
