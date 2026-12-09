#!/usr/bin/env bash
# Run the v1.1 run's final python-pptx builder (assets/builder.py; only its paths were made
# arguments) on the inputs, then export the slide with LibreOffice at 1530 x 2721 px.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base
out=$base/output
work=$(mktemp -d)
python "$here/assets/builder.py" --input "$base/input" --out "$out/edited_onepager.pptx" --work "$work"
rm -rf "$work"
soffice --headless --convert-to \
  'png:impress_png_Export:{"PixelWidth":{"type":"long","value":"1530"},"PixelHeight":{"type":"long","value":"2721"}}' \
  --outdir "$out" "$out/edited_onepager.pptx"
