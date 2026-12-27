#!/usr/bin/env bash
# Export the deck's slide with LibreOffice at 1530 x 2721 px, as an agent would.
set -euo pipefail
out=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output
soffice --headless --convert-to \
  'png:impress_png_Export:{"PixelWidth":{"type":"long","value":"1530"},"PixelHeight":{"type":"long","value":"2721"}}' \
  --outdir "$out" "$out/edited_onepager.pptx"
