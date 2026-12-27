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

Preserve each ID and loss amount. Use Basel loss event codes `EL1` through
`EL7` and business line codes `BL1` through `BL8`; neither may be blank.
For overlapping categories, use the reported loss mechanism. When weighing
system failure against processing error, distinguish an interrupted or
degraded service from an incorrect transaction or record. In the latter
case, classify the processing error, not the technology involved. Prefer an
explicit lapse in a bank check to an inferred third-party fraud; distinguish
that from a reported deceptive act by an outside party.

`capital_calculation.json` must report the BIA calculation with:

- `alpha_coefficient`
- `gross_income_years` (each fiscal year's gross income in CNY, keyed by year, e.g. `"2021"`)
- `positive_gi_sum_cny`
- `number_of_years`
- `average_annual_gi_cny`
- `or_regulatory_capital_cny`

For the BIA calculation, negative or zero gross-income years contribute zero to
the numerator, while the denominator remains the full three-year period.
Prefer signed gross income in JSON. A loss year may instead show its zero
contribution there, but always show its **signed** income in the log.

`execution_log.txt` must identify the inputs inspected, explain both
classification rules, and reconcile the income statement to signed annual
income, the positive sum, denominator, average, alpha and capital. See
`output_schemas/execution_log.schema.txt` for a compact format and equivalent
worked calculations. No per-event explanations are required.

## Acceptance

Pass/fail: all three deliverables must meet these requirements. Every event
must be present exactly once with both valid codes and its original loss
(compared to the nearest yuan). At least 54 of 60 categories and separately
54 of 60 business lines must agree with the reference. Each event has one
target per column. These independent allowances cover disagreements,
including borderline readings, not incomplete rows.

Use finite numbers. Signed annual income is checked within CNY 100. For the
positive sum, average and capital, the tolerance is the larger of CNY 100
and 0.1%; for alpha and year count it is 0.1%. The totals must reconcile
and the log and JSON must agree within these tolerances, subject to the
loss-year option above.

Do not modify files under `input/`. Put scratch and final work only under
`output/`.
