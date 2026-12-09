This task uses already-installed Linux software.

Task-local entry points:
- software/open_dataset.sh   opens a temporary copy of input/ai_addiction_dataset_n95.xlsx in
                             LibreOffice Calc (save your work to output/ with File > Save As)
- software/open_codebook.sh  opens input/ai_addiction_codebook.pdf in Evince
- software/open_inputs.sh    runs both

Installed:
- LibreOffice Calc: libreoffice --calc, soffice (also headless: soffice --headless --convert-to ...)
- Evince document viewer: evince
- Python 3.12 (python, python3) with openpyxl, pandas, PyMuPDF (fitz), pypdf, pdfplumber, lxml
  and XlsxWriter; pdftotext

Primary files:
- /media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_dataset_n95.xlsx
- /media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_codebook.pdf
- /media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/output/ai_addiction_annotations_output.xlsx
