#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME: fails the build when a package the
# runtime manifest names is missing or at another version, or when the Poppler tools or Tesseract
# cannot read the annotated CRF.
set -euo pipefail
base=$1
docs=$base/input/source_documents
python3 - "$docs" <<'PY'
import sys
from importlib.metadata import version

expected = {"lxml": "6.1.0", "pypdf": "6.10.2", "pandas": "2.3.3", "numpy": "2.4.4",
            "python-dateutil": "2.9.0.post0", "pytz": "2026.1.post1", "six": "1.17.0",
            "tzdata": "2026.1", "pillow": "11.3.0", "fonttools": "4.68.0"}
for name, wanted in expected.items():
    assert version(name) == wanted, (name, version(name), wanted)
import fontTools, lxml.etree, numpy, pandas, PIL.Image, pypdf  # noqa: F401,E401

docs = sys.argv[1]
reader = pypdf.PdfReader(f"{docs}/annotated_crf.pdf")
assert len(reader.pages) == 131, len(reader.pages)
root = lxml.etree.parse(f"{docs}/sdtm_define.xml").getroot()
assert root.xpath("//*[local-name()='ItemDef'][@OID='IT.CM.CMSPID']")
print("python", sys.version.split()[0], {name: version(name) for name in expected})
PY
info=$(pdfinfo "$docs/annotated_crf.pdf")
grep -q '^Pages: *131$' <<< "$info"
page=$(pdftotext -layout -f 15 -l 15 "$docs/annotated_crf.pdf" -)
grep -q 'CMSPID' <<< "$page"
pdftoppm -r 150 -f 15 -l 15 -png "$docs/annotated_crf.pdf" "$HOME/page"
python3 -c "import PIL.Image, sys; print('render', PIL.Image.open(sys.argv[1]).size)" "$HOME"/page*.png
tesseract --version 2>&1 | head -1
ocr=$(tesseract "$HOME"/page*.png stdout --psm 6 2> /dev/null)
grep -q 'CMSPID' <<< "$ocr"
pdffonts -f 15 -l 15 "$docs/annotated_crf.pdf" > /dev/null
for tool in python pip pdftotext pdfinfo pdftoppm pdffonts tesseract f2py fonttools pyftsubset ttx; do
  command -v "$tool" > /dev/null || { echo "missing on PATH: $tool" >&2; exit 1; }
done
echo "smoke test passed"
