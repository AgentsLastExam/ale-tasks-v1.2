You are an equity research analyst preparing a one-page Tesla workbook in LibreOffice Calc.

## Variant
`tsla_fy2023`: Single Tesla equity-research workbook using live Yahoo pages plus fixed FY2023 SEC values.

## Runtime Entry Points
- Read the staged instructions: `C:\Users\User\equity_research_summary\tsla_fy2023\input\instruction.md`
- Read the FY2023 financial data: `C:\Users\User\equity_research_summary\tsla_fy2023\input\tsla_fy2023_financials.md`
- Read the allowed public source URLs: `C:\Users\User\equity_research_summary\tsla_fy2023\input\source_urls.txt`
- Launch LibreOffice Calc from: `C:\Users\User\equity_research_summary\tsla_fy2023\software\launch_calc.bat`

## Your Task
Create a single worksheet for a Tesla financial summary workbook.

Use Yahoo Finance for the live market-data / valuation fields.
Use the exact FY2023 values from `C:\Users\User\equity_research_summary\tsla_fy2023\input\tsla_fy2023_financials.md` for the fixed
annual financial-statement sections — do NOT look them up separately.

Read `C:\Users\User\equity_research_summary\tsla_fy2023\input\instruction.md` for the full list of required sections,
exact label text, and which fields must be formulas.

## Output Requirements
- Save exactly one workbook to: `C:\Users\User\equity_research_summary\tsla_fy2023\output\TSLA_Financial_Summary.xlsx`
- The filename must be exactly `TSLA_Financial_Summary.xlsx`
- The worksheet name must contain `TSLA`, for example `TSLA Summary`
- Use spreadsheet formulas (starting with `=`) for all calculated fields
- Section headers should be bold with a colored background fill
- Keep the live Yahoo Finance cells populated with actual numeric values
