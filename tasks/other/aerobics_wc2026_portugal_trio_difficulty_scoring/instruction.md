You are working on Ubuntu.

## Your Task
Inspect the routine video and the FIG Aerobic Gymnastics Code of Points, then
produce a difficulty-element spreadsheet for the routine.

## Visible Inputs
- Video: `/home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/input/trio.mov`
- Rulebook PDF: `/home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/input/FIG Aerobic Gymnastics Code of Points (2025-2028).pdf`

## Output
Write exactly one spreadsheet to `/home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/output/difficulty_element_log.xlsx`.

The spreadsheet must contain exactly these four columns:
- `element_name`
- `FIG_code`
- `credited_value`
- `meets_minimum_standard`

Use one row per detected difficulty element, in chronological order.
The total D-score implied by the `credited_value` column should fall between
`7.0` and `7.2`.
