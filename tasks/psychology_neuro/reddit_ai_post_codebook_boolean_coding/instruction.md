You are completing a psychology coding workbook on a Linux machine.

## Input Files
- Dataset workbook: `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_dataset_n95.xlsx`
- Codebook PDF: `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_codebook.pdf`

## Software
- Open the workbook with `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/software/open_dataset.sh` (it opens a temporary copy in LibreOffice Calc)
- Open the codebook with `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/software/open_codebook.sh`
- Or open both with `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/software/open_inputs.sh`
- LibreOffice Calc (`libreoffice --calc`, `soffice`) and Python 3.12 (`python3`) with openpyxl, pandas, PyMuPDF, pypdf, pdfplumber, lxml and XlsxWriter are installed. The machine has 4 CPUs, 15 GB of memory and no network.

## What You Must Do
1. Read the codebook and inspect the Reddit post workbook.
2. For each nonempty post row (Excel rows 2 through 96), fill the annotation columns F through AR.
3. Choose exactly one focus label in columns F through H for each post row.
4. Save the completed workbook exactly to `/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/output/ai_addiction_annotations_output.xlsx`.

## Rules
- Keep the existing post metadata in columns A through E intact.
- Use boolean annotations in columns F through AR.
- Do not modify files under `input/`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
