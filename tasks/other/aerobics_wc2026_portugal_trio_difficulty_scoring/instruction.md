You are working on Ubuntu.

## Your Task
Inspect the routine video and the FIG Aerobic Gymnastics Code of Points, then
produce a difficulty-element spreadsheet for the routine.

## Visible Inputs
- Video: `/media/user/data/agenthle/other/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/input/trio.mov`
- Rulebook PDF: `/media/user/data/agenthle/other/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/input/FIG Aerobic Gymnastics Code of Points (2025-2028).pdf`

The machine has no network. VLC, LibreOffice Calc, ffmpeg and ffprobe, ImageMagick, poppler-utils,
and Python 3.12 with openpyxl, pandas, NumPy, Pillow, OpenCV and PyMuPDF are installed.

## Output
Write one spreadsheet to `/media/user/data/agenthle/other/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/output/difficulty_element_log.xlsx`.

Put the table at the top of the workbook's first sheet. Its header row must name exactly these four
columns, in any order:
- `element_name`
- `FIG_code`
- `credited_value`
- `meets_minimum_standard`

Use one row per detected difficulty element, in chronological order.
- `element_name`: the element's name.
- `FIG_code`: the element's code in the Code of Points.
- `credited_value`: the value the Code of Points gives the element itself, or 0 if it is not
  credited. A connection bonus is neither a row of its own nor added to any element's value.
- `meets_minimum_standard`: `Y` if the element meets its minimum requirements and is credited,
  `N` if it does not, in which case its `credited_value` is 0.

The values in the `credited_value` column should add up to between `7.0` and `7.2`. This is
their plain sum: no connection bonus is included and nothing is divided.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
