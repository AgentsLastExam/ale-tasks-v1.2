#!/usr/bin/env bash
# Export the slide through PDF (LibreOffice) and rasterise page 1 at 1530 px wide with PyMuPDF.
set -euo pipefail
out=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output
work=$(mktemp -d)
soffice --headless --convert-to pdf --outdir "$work" "$out/edited_onepager.pptx"
python - "$work/edited_onepager.pdf" "$out/edited_onepager.png" <<'PY'
import sys
import fitz
page = fitz.open(sys.argv[1])[0]
zoom = 1530 / page.rect.width
page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(sys.argv[2])
PY
rm -rf "$work"
