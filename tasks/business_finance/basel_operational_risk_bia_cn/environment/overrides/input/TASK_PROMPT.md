# Basel Operational Risk Classification And BIA Capital

You are working on a Linux machine as an operational-risk analyst.

## Goal

Classify 60 Chinese operational-risk loss events into Basel loss event
categories and Basel business lines, then calculate operational-risk regulatory
capital under the Basel Basic Indicator Approach (BIA), deriving each year's gross
income from the income statements with the definition in the parameters workbook.

## Visible Inputs

- `input/operational_risk_events.xlsx`: 60 raw loss events with Chinese descriptions, loss amounts, dates, and involved departments.
- `input/loss_event_categories.xlsx`: Basel loss event category definitions and keyword guidance.
- `input/business_line_mapping.xlsx`: Basel business line definitions and keyword guidance.
- `input/business_line_policy.md`: how to apply those definitions; follow it for every event.
- `input/capital_calculation_params.xlsx`: BIA alpha coefficient, the gross-income definition, and the bank's
  income statements for the three fiscal years.
- `input/output_schemas/`: required output schemas and examples.

## Required Outputs

Write final files under `output/`:

- `classified_events.csv`
- `capital_calculation.json`
- `execution_log.txt`

`classified_events.csv` must contain exactly one row for each input event and
these columns:

`Event_ID,Loss_Event_Category,Business_Line,Loss_Amount_CNY`

Use Basel loss event codes `EL1` through `EL7` and business line codes `BL1`
through `BL8`.

`capital_calculation.json` must report the BIA calculation with:

- `alpha_coefficient`
- `gross_income_years` (each fiscal year's gross income in CNY, keyed by year, e.g. `"2021"`)
- `positive_gi_sum_cny`
- `number_of_years`
- `average_annual_gi_cny`
- `or_regulatory_capital_cny`

For the BIA calculation, negative or zero gross-income years contribute zero to
the numerator, while the denominator remains the full three-year period.

Do not modify files under `input/`. Put scratch and final work only under
`output/`.
