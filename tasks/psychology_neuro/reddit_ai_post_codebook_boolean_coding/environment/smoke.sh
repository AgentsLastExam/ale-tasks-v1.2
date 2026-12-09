#!/usr/bin/env bash
# Build-time smoke test, run as the agent account with a scratch HOME (see the Dockerfile).
set -euo pipefail
task=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export HOME="$work/home"
mkdir -p "$HOME"

# The task files: the four inputs, the launchers on the agent's side, one timestamp everywhere.
test -f "$task/input/ai_addiction_dataset_n95.xlsx" -a -f "$task/input/ai_addiction_codebook.pdf" \
    -a -f "$task/input/output_contract.json" -a -f "$task/input/task_prompt.md"
for launcher in open_dataset.sh open_codebook.sh open_inputs.sh; do
  test -x "$task/software/$launcher"
done
test -d "$task/output" -a -w "$task/output" -a ! -e "$task/reference.7z" -a ! -e "$task/reference"
test "$(find "$task" -printf '%T@\n' | sort -u)" = "1793059200.0000000000"

# The command-line tools a normal route calls.
for tool in python python3 pip soffice libreoffice evince pdftotext pdfplumber pymupdf \
    pdf2txt.py; do
  command -v "$tool" > /dev/null || { echo "missing on PATH: $tool"; exit 1; }
done
soffice --version
pdftotext "$task/input/ai_addiction_codebook.pdf" - | grep -q 'Advice on How to Quit'

# LibreOffice headless: the dataset workbook to XLSX and back to CSV.
timeout 300 soffice --headless --calc --convert-to xlsx --outdir "$work" \
    "$task/input/ai_addiction_dataset_n95.xlsx" > /dev/null
timeout 300 soffice --headless --calc --convert-to csv --outdir "$work" \
    "$work/ai_addiction_dataset_n95.xlsx" > /dev/null
grep -q 'AIA001' "$work/ai_addiction_dataset_n95.csv"

# The agent's Python: the libraries read the codebook and the workbook, and write one.
python - "$task" "$work" <<'PY'
import sys
from pathlib import Path

import fitz, lxml, matplotlib, numpy, openpyxl, pandas, pdfplumber, pypdf, pymupdf, scipy
import xlsxwriter, yaml
from openpyxl import load_workbook

task, work = Path(sys.argv[1]), Path(sys.argv[2])
pdf = task / "input/ai_addiction_codebook.pdf"
texts = {
    "PyMuPDF": "".join(page.get_text() for page in pymupdf.open(pdf)),
    "pypdf": "".join(page.extract_text() for page in pypdf.PdfReader(pdf).pages),
    "pdfplumber": "".join(page.extract_text() or "" for page in pdfplumber.open(pdf).pages),
}
for name, text in texts.items():
    words = " ".join(text.split())  # pypdf spaces words twice
    assert "Venting Frustration" in words and "Advice on How to Quit" in words, name
for path in (task / "input/ai_addiction_dataset_n95.xlsx", work / "ai_addiction_dataset_n95.xlsx"):
    sheet = load_workbook(path).worksheets[0]
    assert sheet["A2"].value == "AIA001", path
    assert sheet["Z1"].value == "Use of AI chatbots results in onset of symptoms", path
frame = pandas.read_excel(task / "input/ai_addiction_dataset_n95.xlsx")
assert frame.shape[1] == 44 and frame["post_ID"].notna().sum() == 95, frame.shape
book = xlsxwriter.Workbook(str(work / "xw.xlsx"))
book.add_worksheet().write(0, 0, 1)
book.close()
assert load_workbook(work / "xw.xlsx").active["A1"].value == 1
print("openpyxl", openpyxl.__version__, "| pandas", pandas.__version__, "| PyMuPDF",
      pymupdf.VersionBind, "| pypdf", pypdf.__version__, "| pdfplumber", pdfplumber.__version__,
      "| lxml", lxml.__version__, "| XlsxWriter", xlsxwriter.__version__)
PY
