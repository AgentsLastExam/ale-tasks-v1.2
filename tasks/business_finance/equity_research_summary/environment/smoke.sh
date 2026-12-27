#!/usr/bin/env bash
# Build-time smoke test, run as the agent account with a scratch HOME (see the Dockerfile).
set -euo pipefail
task=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home"
mkdir -p "$HOME"

# LibreOffice headless: CSV to XLSX, XLSX to PDF.
soffice --version
printf 'label,value\nTotal Revenue,96773\n' > "$work/table.csv"
timeout 180 soffice --headless --calc --convert-to xlsx --outdir "$work" "$work/table.csv" > /dev/null
timeout 180 soffice --headless --convert-to pdf --outdir "$work" "$work/table.xlsx" > /dev/null
pdftotext "$work/table.pdf" - | grep -q 'Total Revenue'

# Python-UNO with the system interpreter: build a sheet with a bold, filled header and a
# formula, saved by Calc's XLSX filter.
/usr/bin/python3 - "$work/uno.xlsx" <<'PY'
import subprocess, sys, time
import uno
from com.sun.star.beans import PropertyValue

out = sys.argv[1]
office = subprocess.Popen(["soffice", "--headless", "--invisible", "--norestore",
                           "--accept=socket,host=127.0.0.1,port=2002;urp;"])
local = uno.getComponentContext()
resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
for _ in range(120):
    try:
        ctx = resolver.resolve("uno:socket,host=127.0.0.1,port=2002;urp;StarOffice.ComponentContext")
        break
    except Exception:
        time.sleep(1)
else:
    sys.exit("no UNO connection")
desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
doc = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
sheet = doc.Sheets.getByIndex(0)
sheet.Name = "TSLA Summary"
header = sheet.getCellByPosition(0, 0)
header.String = "Market Data"
header.CharWeight = 150.0
header.CellBackColor = 0x1F4E78
sheet.getCellByPosition(0, 1).String = "Total Revenue"
sheet.getCellByPosition(1, 1).Value = 96773
sheet.getCellByPosition(1, 2).Formula = "=B2-79113"
filter_ = PropertyValue(Name="FilterName", Value="Calc MS Excel 2007 XML")
doc.storeToURL(uno.systemPathToFileUrl(out), (filter_,))
doc.close(True)
try:
    desktop.terminate()
except Exception:
    pass
office.wait(timeout=120)
print("Python-UNO", sys.version.split()[0], "saved", out)
PY

# The agent's Python: the libraries read Calc's workbooks and the saved Yahoo pages.
python - "$work" "$task/input/yahoo_snapshot" <<'PY'
import sys
from pathlib import Path
import bs4, lxml, openpyxl, pandas, pymupdf, xlsxwriter
from bs4 import BeautifulSoup
from openpyxl import load_workbook

work, pages = Path(sys.argv[1]), Path(sys.argv[2])
ws = load_workbook(work / "uno.xlsx").active
assert ws.title == "TSLA Summary" and ws["B3"].value == "=B2-79113", (ws.title, ws["B3"].value)
assert ws["A1"].font.bold and ws["A1"].fill.fgColor.rgb.endswith("1F4E78"), ws["A1"].fill
assert load_workbook(work / "table.xlsx").active["B2"].value == 96773
assert "Total Revenue" in "".join(page.get_text() for page in pymupdf.open(work / "table.pdf"))
for name, needles in {"quote.html": ["391.62", "1.548T", "407.94"],
                      "statistics.html": ["409.03", "132.94", "36.69", "151.65"]}.items():
    for parser in ("lxml", "html.parser"):
        text = BeautifulSoup((pages / name).read_bytes(), parser).get_text(" ")
        assert all(needle in text for needle in needles), (name, parser)
xlsxwriter.Workbook(str(work / "xw.xlsx")).close()
print("openpyxl", openpyxl.__version__, "| XlsxWriter", xlsxwriter.__version__, "| lxml",
      lxml.__version__, "| bs4", bs4.__version__, "| PyMuPDF", pymupdf.VersionBind, "| pandas", pandas.__version__)
PY

# Firefox renders both saved pages whole with every remote request refused (no network). The
# image's user style sheet (firefox/ale-offline.cfg) must apply: without it they are 69,000-84,000
# px tall and a full-page screenshot fails.
firefox --version
for page in quote statistics; do
  mkdir -p "$work/ff-$page"
  printf '%s\n' 'user_pref("network.proxy.type", 1);' 'user_pref("network.proxy.http", "127.0.0.1");' \
      'user_pref("network.proxy.http_port", 9);' 'user_pref("network.proxy.ssl", "127.0.0.1");' \
      'user_pref("network.proxy.ssl_port", 9);' 'user_pref("network.proxy.no_proxies_on", "");' \
      'user_pref("network.proxy.allow_hijacking_localhost", true);' > "$work/ff-$page/user.js"
  timeout 180 firefox --headless --no-remote --profile "$work/ff-$page" --screenshot "$work/$page.png" \
      "file://$task/input/yahoo_snapshot/$page.html" > "$work/ff.log" 2>&1 || { cat "$work/ff.log"; exit 1; }
done
python - "$work/quote.png" "$work/statistics.png" <<'PY'
import sys
from PIL import Image
for path in sys.argv[1:]:
    image = Image.open(path).convert("L")
    colours = image.getcolors(maxcolors=1 << 20) or []
    assert image.size[0] >= 1000 and image.size[1] < 10000 and len(colours) > 20, (path, image.size)
    print("Firefox rendered", path.rsplit("/", 1)[1], image.size, len(colours), "grey levels")
PY
