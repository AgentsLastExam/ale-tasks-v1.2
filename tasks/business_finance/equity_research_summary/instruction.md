You are an equity research analyst preparing a one-page Tesla workbook in LibreOffice Calc.

## Variant
`tsla_fy2023`: Single Tesla equity-research workbook using staged Yahoo Finance pages plus fixed FY2023 SEC values.

## Runtime Entry Points
- Read the staged instructions: `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/input/instruction.md`
- Read the FY2023 financial data: `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/input/tsla_fy2023_financials.md`
- Read the staged Yahoo Finance pages: `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/input/yahoo_snapshot/` (its `README.txt` says what they are)
- Use LibreOffice Calc. Launch it with `libreoffice --calc` or use headless Calc.

## Your Task
Create a single worksheet for the Tesla report and leave it active. Put the complete
summary on this sheet, not across tabs. The saved report must print on one page
in Calc, in either orientation. Keep each section's fields under its own header.
All required header text, labels and values must be visible without clipping or
overflow marks; use readable type (at least 6 pt after print scaling).
Other tabs may contain supporting material such as sources, raw inputs or
calculation notes, but not another summary or dashboard. The one-page limit
applies to the active report, not the supporting material.

Use the staged Yahoo Finance pages in `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/input/yahoo_snapshot/`
(captured 2026-10-27, about 04:00 UTC) for the live market-data / valuation fields, entering each
value as the pages give it.
Use the exact FY2023 values from `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/input/tsla_fy2023_financials.md` for the fixed
annual financial-statement sections — do NOT look them up separately.

Read `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/input/instruction.md` for the full list of required sections,
exact label text, and which fields must be formulas.

## Output Requirements
- Save exactly one workbook to: `/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023/output/TSLA_Financial_Summary.xlsx`
- The filename must be exactly `TSLA_Financial_Summary.xlsx`
- The worksheet name must contain `TSLA`, for example `TSLA Summary`
- Use spreadsheet formulas (starting with `=`) for all calculated fields
- Section headers should be bold with a colored background fill
- Enter Yahoo Finance inputs as numeric constants, not text or formulas; number formats are fine.
- Use an immediately adjacent value cell on either side of each label. See the staged brief for merged cells and multi-panel layouts.

The machine has no network. LibreOffice Calc 7.3, Firefox, and Python 3.12 (`python3`) with
openpyxl, XlsxWriter, pandas, lxml, Beautiful Soup and PyMuPDF are installed. LibreOffice's
Python-UNO bridge (`import uno`) works only with the system interpreter `/usr/bin/python3`
(Python 3.10).

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
