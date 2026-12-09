#!/usr/bin/env bash
# Open a temporary copy of the dataset workbook in LibreOffice Calc, so that nothing, not even
# Calc's lock file, is written under input/. Save the coded workbook with File > Save As to
# output/ai_addiction_annotations_output.xlsx (Excel 2007-365 format).
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
copy=$(mktemp -d "${TMPDIR:-/tmp}/reddit-coding.XXXXXX")/ai_addiction_dataset_n95.xlsx
cp "$root/input/ai_addiction_dataset_n95.xlsx" "$copy"
chmod u+w "$copy"
export DISPLAY="${DISPLAY:-:1}"
nohup libreoffice --calc --norestore --nologo "$copy" > /dev/null 2>&1 &
echo "Opened a copy of the dataset in LibreOffice Calc: $copy"
echo "Save the coded workbook as $root/output/ai_addiction_annotations_output.xlsx"
