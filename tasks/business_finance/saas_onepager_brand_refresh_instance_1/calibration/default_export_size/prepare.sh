#!/usr/bin/env bash
# Export the slide with LibreOffice's default PNG size (no size options).
set -euo pipefail
out=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output
soffice --headless --convert-to png --outdir "$out" "$out/edited_onepager.pptx"
