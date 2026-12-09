# Tesla Equity Research Summary Task

Build a single-sheet workbook named `TSLA_Financial_Summary.xlsx`.

## Data Sources

1. **Market data**: Use the staged Yahoo Finance quote and statistics pages for Tesla (`TSLA`) in `yahoo_snapshot/` (captured 2026-10-27, about 04:00 UTC) — see `yahoo_snapshot/README.txt`.
2. **FY2023 financial data**: Use the exact values provided in `tsla_fy2023_financials.md` (do NOT look them up separately).

## Required Sections and Labels

Your workbook must contain the following six sections. Use the **exact label text** listed below in column A (or whichever column you use for labels), with values in the adjacent column. The layout and cell positions are up to you — organize the sections however you prefer.

### Section: Market Data (from Yahoo Finance)

Section header text must contain "Market Data". Use these labels:

- Current Price ($)
- Market Cap ($B)
- Shares Outstanding (B)
- 52-Week High ($)
- 52-Week Low ($)

### Section: Valuation Metrics (from Yahoo Finance)

Section header text must contain "Valuation Metrics". Use these labels:

- Trailing P/E
- Forward P/E
- PEG Ratio
- Price / Sales
- Price / Book
- EV / Revenue
- EV / EBITDA

### Section: Income Statement (FY 2023, $mm)

Section header text must contain "Income Statement". Use these labels:

- Total Revenue — value from financials file
- Cost of Revenue — value from financials file
- Gross Profit — **formula**: Total Revenue minus Cost of Revenue
- Gross Margin % — **formula**: Gross Profit divided by Total Revenue
- Operating Expenses — value from financials file
- Operating Income — **formula**: Gross Profit minus Operating Expenses
- Operating Margin % — **formula**: Operating Income divided by Total Revenue
- Net Income — value from financials file
- Net Margin % — **formula**: Net Income divided by Total Revenue

### Section: Balance Sheet (FY 2023, $mm)

Section header text must contain "Balance Sheet". Use these labels:

- Total Assets — value from financials file
- Total Liabilities — value from financials file
- Total Equity — **formula**: Total Assets minus Total Liabilities
- Cash & Equivalents — value from financials file
- Total Debt — value from financials file
- Debt / Equity — **formula**: Total Debt divided by Total Equity

### Section: Cash Flow (FY 2023, $mm)

Section header text must contain "Cash Flow". Use these labels:

- Operating Cash Flow — value from financials file
- Capital Expenditures — value from financials file
- Free Cash Flow — **formula**: Operating Cash Flow minus Capital Expenditures
- FCF Margin % — **formula**: Free Cash Flow divided by Total Revenue

### Section: Key Metrics Dashboard

Section header text must contain "Key Metrics Dashboard". Use these labels and formulas:

- Market Cap / Revenue (x) — **formula**: Market Cap (in $mm) divided by Total Revenue
- Trailing P/E (x) — **formula**: references Trailing P/E from the Valuation section
- ROE — **formula**: Net Income divided by Total Equity
- Free Cash Flow Yield — **formula**: Free Cash Flow divided by Market Cap (in $mm)
- Debt / Total Assets — **formula**: Total Debt divided by Total Assets

## Output

- Save the finished workbook to: `output/TSLA_Financial_Summary.xlsx`
- The filename must be exactly `TSLA_Financial_Summary.xlsx`

## Rules

- Use spreadsheet **formulas** (starting with `=`) for all calculated fields listed above — not hardcoded values.
- Section headers should be **bold** with a **colored background fill**.
- Keep the live Yahoo Finance cells populated with actual numeric values.
- Launch LibreOffice Calc with `libreoffice --calc`.
