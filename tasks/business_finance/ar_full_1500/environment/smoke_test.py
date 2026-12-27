"""Build-time smoke test: the archive is complete and every tool the instruction names works offline."""

import csv
import subprocess
import sys
from pathlib import Path

import fitz
import openpyxl
import pandas
import pdfminer
import pdfplumber
import pypdf
import xlsxwriter

base = Path(sys.argv[1])
ann = base / "input" / "announcements"
names = [n.strip() for n in (base / "input" / "file_list.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
with (ann / "index.csv").open(encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f))
assert rows and list(rows[0]) == ["证券代码", "证券简称", "公告日期", "公告标题", "公告类型", "文件"], list(rows[0])
listed = {r["文件"] for r in rows}
on_disk = {f"pdf/{p.name}" for p in (ann / "pdf").iterdir()}
assert listed == on_disk, (len(listed), len(on_disk))
for p in (base / "input").rglob("*"):
    mode = p.stat().st_mode & 0o777
    assert mode == (0o755 if p.is_dir() else 0o644), (p, oct(mode))
    assert p.owner() == "user", p
print("file_list", len(names), "announcements", len(rows))

sample = ann / rows[0]["文件"]
doc = fitz.open(sample)
text = doc[0].get_text()
with pdfplumber.open(sample) as pdf:
    text2 = pdf.pages[0].extract_text() or ""
assert text.strip() and text2.strip(), "no text layer on the first page of " + str(sample)
assert len(pypdf.PdfReader(sample).pages) == doc.page_count
out = subprocess.run(["pdftotext", "-f", "1", "-l", "1", str(sample), "-"], capture_output=True, text=True, check=True)
assert out.stdout.strip()
print("PyMuPDF", fitz.VersionBind, "pdfplumber", pdfplumber.__version__, "pdfminer.six", pdfminer.__version__,
      "pypdf", pypdf.__version__, "pandas", pandas.__version__, "openpyxl", openpyxl.__version__,
      "XlsxWriter", xlsxwriter.__version__)
