#!/usr/bin/env bash
# Build-time check, run as the agent account with a scratch HOME: the Python packages import,
# python-pptx writes a deck with a native chart and table, LibreOffice 25.2.7.2 converts it to
# PNG and PDF headless, its own Python imports uno, PyMuPDF rasterises the logo SVG, the pip
# packages' command-line tools are on PATH, and the brand fonts resolve.
set -euo pipefail
base=$1
work=$(mktemp -d)
cd "$work"
soffice --version | tee version.txt
grep -q '^LibreOffice 25\.2\.7\.2 ' version.txt
libreoffice --version | grep -q '^LibreOffice 25\.2\.7\.2 '
test -x "$(command -v simpress)"
python - "$base" <<'PY'
import sys
from pathlib import Path
import cv2, fitz, lxml, numpy, PIL, pptx, xlsxwriter
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Emu
base = Path(sys.argv[1])
assert cv2.QRCodeDetector() is not None
assert pptx.__version__ == "1.0.2", pptx.__version__
prs = Presentation()
prs.slide_width, prs.slide_height = Emu(5143500), Emu(9147352)
s = prs.slides.add_slide(prs.slide_layouts[6])
s.shapes.add_textbox(Emu(300000), Emu(300000), Emu(4000000), Emu(500000)).text_frame.text = "Operational clarity"
cd = CategoryChartData(); cd.categories = ["Jan", "Feb"]; cd.add_series("x", (61, 66))
s.shapes.add_chart(XL_CHART_TYPE.LINE, Emu(300000), Emu(1000000), Emu(4000000), Emu(2000000), cd)
s.shapes.add_table(2, 2, Emu(300000), Emu(3300000), Emu(4000000), Emu(800000))
s.shapes.add_picture(str(base / "input/assets/qr_code.png"), Emu(300000), Emu(4300000), Emu(800000), Emu(800000))
prs.save("smoke.pptx")
pix = fitz.open(str(base / "input/assets/logo_dark.svg"))[0].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=True)
pix.save("logo.png")
assert fitz.open(str(base / "input/brand_guide.pdf"))[0].get_text().startswith("NorthstarOS Brand Guide")
print("python ok", sys.version.split()[0], fitz.VersionBind, PIL.__version__, lxml.__version__, numpy.__version__)
PY
soffice --headless --convert-to png --outdir out smoke.pptx >/dev/null 2>&1
soffice --headless --convert-to pdf --outdir out smoke.pptx >/dev/null 2>&1
pdftotext out/smoke.pdf - | grep -q 'Operational clarity'
python -c "from PIL import Image; im = Image.open('out/smoke.png'); im.load(); print('png', im.size)"
/opt/libreoffice25.2/program/python -c "import uno, sys; print('uno ok', sys.version.split()[0])"
command -v pymupdf >/dev/null && command -v fonttools >/dev/null
for f in Georgia Arial Calibri Cambria; do fc-match "$f"; done
cd / && rm -rf "$work"
