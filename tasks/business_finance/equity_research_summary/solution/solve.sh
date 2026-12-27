#!/usr/bin/env bash
# Reference solution, done as the agent would and offline: Beautiful Soup reads the staged Yahoo
# Finance pages (the quote page's close and intraday market cap, the statistics page's share count
# and the Current column of its valuation table) and the FY2023 values from the financials file;
# /usr/bin/python3 then builds the workbook in headless LibreOffice Calc through Python-UNO, with
# bold, filled section headers and the instruction's formulas, and saves it with Calc's XLSX
# filter. A failing step fails the oracle.
set -euo pipefail
T=/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

python3 - "$T/input" "$work/values.json" <<'PY'
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

inputs, out = Path(sys.argv[1]), Path(sys.argv[2])
pages = inputs / "yahoo_snapshot"


def number(text):
    """'1.548T' -> 1548.0 ($B), '3.95B' -> 3.95 (billions), '409.03' -> 409.03."""
    text = text.strip().replace(",", "")
    scale = {"T": 1000.0, "B": 1.0}.get(text[-1:], None)
    return float(text[:-1]) * scale if scale else float(text)


quote = BeautifulSoup((pages / "quote.html").read_bytes(), "lxml")
price = quote.select_one('[data-testid="qsp-price"]').get_text(strip=True)
close = quote.find(string=lambda s: s.strip().startswith("At close:") and s.parent.name != "script")
assert close is not None, "no 'At close' line on the quote page"
stats = {}
for item in quote.select('[data-testid="quote-statistics"] li'):
    label, value = (part.get_text(" ", strip=True) for part in item.find_all("span", recursive=False)[:2])
    stats[label] = value
low, high = (number(v) for v in stats["52 Week Range"].split(" - "))

statistics = BeautifulSoup((pages / "statistics.html").read_bytes(), "lxml")
valuation = {}
shares = None
for table in statistics.find_all("table"):
    rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
    if rows and len(rows[0]) > 1 and rows[0][1] == "Current":
        valuation = {row[0]: row[1] for row in rows[1:]}
    for row in rows:
        if len(row) == 2 and re.fullmatch(r"Shares Outstanding \d*", row[0]):
            shares = number(row[1])
live = {
    "Current Price ($)": float(price),
    "Market Cap ($B)": number(stats["Market Cap (intraday)"]),
    "Shares Outstanding (B)": shares,
    "52-Week High ($)": high,
    "52-Week Low ($)": low,
    "Trailing P/E": number(valuation["Trailing P/E"]),
    "Forward P/E": number(valuation["Forward P/E"]),
    "PEG Ratio": number(valuation["PEG Ratio (current)"]),
    "Price / Sales": number(valuation["Price/Sales"]),
    "Price / Book": number(valuation["Price/Book"]),
    "EV / Revenue": number(valuation["Enterprise Value/Revenue"]),
    "EV / EBITDA": number(valuation["Enterprise Value/EBITDA"]),
}
assert all(isinstance(v, float) for v in live.values()), live

fixed = {}
for line in (inputs / "tsla_fy2023_financials.md").read_text(encoding="utf-8").splitlines():
    match = re.fullmatch(r"\|\s*([^|]+?)\s*\|\s*(-?[\d,]+)\s*\|", line.strip())
    if match:
        fixed[match.group(1)] = int(match.group(2).replace(",", ""))
assert len(fixed) == 10, fixed
json.dump({"live": live, "fixed": fixed, "as_of": close.strip()}, out.open("w"), indent=1)
print(json.dumps(live))
PY

/usr/bin/python3 - "$work/values.json" "$T/output/TSLA_Financial_Summary.xlsx" <<'PY'
import json
import subprocess
import sys
import time

import uno
from com.sun.star.beans import PropertyValue

values, out = json.load(open(sys.argv[1])), sys.argv[2]
live, fixed = values["live"], values["fixed"]
office = subprocess.Popen(["soffice", "--headless", "--invisible", "--norestore", "--nologo",
                           "--accept=socket,host=127.0.0.1,port=2002;urp;"])
local = uno.getComponentContext()
resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
for _ in range(180):
    try:
        ctx = resolver.resolve("uno:socket,host=127.0.0.1,port=2002;urp;StarOffice.ComponentContext")
        break
    except Exception:
        time.sleep(1)
else:
    sys.exit("no UNO connection to LibreOffice")
desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
doc = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
sheet = doc.Sheets.getByIndex(0)
sheet.Name = "TSLA Summary"
formats = doc.NumberFormats
locale = uno.createUnoStruct("com.sun.star.lang.Locale")


def number_format(code):
    key = formats.queryKey(code, locale, False)
    return key if key != -1 else formats.addNew(code, locale)


PERCENT, MULTIPLE, MILLIONS = number_format("0.0%"), number_format('0.00"x"'), number_format("#,##0")
row = 0
cells = {}


def put(label=None, value=None, header=False, fmt=None):
    global row
    if label is not None:
        cell = sheet.getCellByPosition(0, row)
        cell.String = label
        if header:
            for column in (0, 1):
                target = sheet.getCellByPosition(column, row)
                target.CharWeight = 150.0  # bold
                target.CellBackColor = 0x1F4E78
                target.CharColor = 0xFFFFFF
    if value is not None:
        target = sheet.getCellByPosition(1, row)
        if isinstance(value, str):
            target.Formula = value
        else:
            target.Value = value
        if fmt is not None:
            target.NumberFormat = fmt
        cells[label] = f"B{row + 1}"
    row += 1


c = lambda label: cells[label]
title = sheet.getCellByPosition(0, row)
title.String = "Tesla, Inc. (TSLA) — Equity Research Summary"
title.CharWeight = 150.0
title.CharHeight = 14
row += 1
put(f"Sources: Yahoo Finance, {values['as_of']} (pages saved 2026-10-27); FY2023: SEC 10-K values supplied")
row += 1
put("Market Data", header=True)
for label in ("Current Price ($)", "Market Cap ($B)", "Shares Outstanding (B)", "52-Week High ($)", "52-Week Low ($)"):
    put(label, live[label])
row += 1
put("Valuation Metrics", header=True)
for label in ("Trailing P/E", "Forward P/E", "PEG Ratio", "Price / Sales", "Price / Book", "EV / Revenue", "EV / EBITDA"):
    put(label, live[label])
row += 1
put("Income Statement (FY 2023, $mm)", header=True)
put("Total Revenue", fixed["Total Revenue"], fmt=MILLIONS)
put("Cost of Revenue", fixed["Cost of Revenue"], fmt=MILLIONS)
put("Gross Profit", f"={c('Total Revenue')}-{c('Cost of Revenue')}", fmt=MILLIONS)
put("Gross Margin %", f"={c('Gross Profit')}/{c('Total Revenue')}", fmt=PERCENT)
put("Operating Expenses", fixed["Operating Expenses"], fmt=MILLIONS)
put("Operating Income", f"={c('Gross Profit')}-{c('Operating Expenses')}", fmt=MILLIONS)
put("Operating Margin %", f"={c('Operating Income')}/{c('Total Revenue')}", fmt=PERCENT)
put("Net Income", fixed["Net Income"], fmt=MILLIONS)
put("Net Margin %", f"={c('Net Income')}/{c('Total Revenue')}", fmt=PERCENT)
row += 1
put("Balance Sheet (FY 2023, $mm)", header=True)
put("Total Assets", fixed["Total Assets"], fmt=MILLIONS)
put("Total Liabilities", fixed["Total Liabilities"], fmt=MILLIONS)
put("Total Equity", f"={c('Total Assets')}-{c('Total Liabilities')}", fmt=MILLIONS)
put("Cash & Equivalents", fixed["Cash & Equivalents"], fmt=MILLIONS)
put("Total Debt", fixed["Total Debt"], fmt=MILLIONS)
put("Debt / Equity", f"={c('Total Debt')}/{c('Total Equity')}", fmt=MULTIPLE)
row += 1
put("Cash Flow (FY 2023, $mm)", header=True)
put("Operating Cash Flow", fixed["Operating Cash Flow"], fmt=MILLIONS)
put("Capital Expenditures", fixed["Capital Expenditures"], fmt=MILLIONS)
put("Free Cash Flow", f"={c('Operating Cash Flow')}-{c('Capital Expenditures')}", fmt=MILLIONS)
put("FCF Margin %", f"={c('Free Cash Flow')}/{c('Total Revenue')}", fmt=PERCENT)
row += 1
put("Key Metrics Dashboard", header=True)
put("Market Cap / Revenue (x)", f"={c('Market Cap ($B)')}*1000/{c('Total Revenue')}", fmt=MULTIPLE)
put("Trailing P/E (x)", f"={c('Trailing P/E')}", fmt=MULTIPLE)
put("ROE", f"={c('Net Income')}/{c('Total Equity')}", fmt=PERCENT)
put("Free Cash Flow Yield", f"={c('Free Cash Flow')}/({c('Market Cap ($B)')}*1000)", fmt=PERCENT)
put("Debt / Total Assets", f"={c('Total Debt')}/{c('Total Assets')}", fmt=PERCENT)
sheet.getColumns().getByIndex(0).Width = 11500
sheet.getColumns().getByIndex(1).Width = 4500
sheet.getCellRangeByName("A1:B1").merge(True)
source_line = sheet.getCellRangeByName("A2:B2")
source_line.merge(True)
source_line.IsTextWrapped = True
sheet.Rows.getByIndex(1).Height = 1300
page = doc.StyleFamilies.getByName("PageStyles").getByName(sheet.PageStyle)
page.ScaleToPagesX = 1
page.ScaleToPagesY = 1
sheet.setPrintAreas((sheet.getCellRangeByName(f"A1:B{row}").RangeAddress,))
doc.calculateAll()
errors = [label for label, ref in cells.items() if sheet.getCellRangeByName(ref).getError()]
assert not errors, f"Calc reports errors in {errors}"
store = PropertyValue()
store.Name, store.Value = "FilterName", "Calc MS Excel 2007 XML"
doc.storeToURL(uno.systemPathToFileUrl(out), (store,))
doc.close(True)
try:
    desktop.terminate()
except Exception:
    pass
office.wait(timeout=120)
print("Calc saved", out)
PY

python3 - "$T/output/TSLA_Financial_Summary.xlsx" <<'PY'
import sys
from openpyxl import load_workbook

ws = load_workbook(sys.argv[1]).active
formulas = [c.value for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
assert ws.title == "TSLA Summary" and len(formulas) == 14, (ws.title, formulas)
print("workbook has", len(formulas), "formulas")
PY
