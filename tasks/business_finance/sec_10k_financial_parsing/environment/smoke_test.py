"""Build-time smoke test, run as the agent account: the staged runtime works offline on the inputs."""

import importlib.metadata as md
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

base = Path(sys.argv[1])
inp = base / "input"
expected = {"pdfplumber": "0.11.7", "pypdf": "5.4.0", "pydantic": "2.11.3", "pdfminer.six": "20250506",
            "pypdfium2": "5.7.0", "jsonschema": "4.25.1"}
for name, version in expected.items():
    assert md.version(name) == version, (name, md.version(name))

import jsonschema
import pdfplumber
import pypdf
import pypdfium2

manifest = json.loads((inp / "filings/manifest.json").read_text())
assert len(manifest) == 100 and all((inp / "filings" / m["local_path"]).is_file() for m in manifest)
exhibits = sorted(p.name for p in (inp / "filings").glob("*_EX13.pdf"))
assert exhibits == [f"PFE_10K_{y}_EX13.pdf" for y in range(2015, 2020)] + [f"WMT_10K_{y}_EX13.pdf" for y in range(2015, 2018)], exhibits
assert len(list((inp / "validation").glob("*.pdf"))) == 5

with pdfplumber.open(inp / "filings/PFE_10K_2015_EX13.pdf") as pdf:
    text = "\n".join(page.extract_text() or "" for page in pdf.pages[110:113])
assert "Consolidated Statements of Income" in text and "48,851" in text, text[:500]
assert "Apple Inc." in (pypdf.PdfReader(inp / "filings/AAPL_10K_2024.pdf").pages[0].extract_text() or "")
assert pypdfium2.PdfDocument(str(inp / "validation/MSFT_10K_2024.pdf"))[0].get_textpage().get_text_range()
for tool in ("pdftotext", "pdfinfo", "pdfplumber", "pdf2txt.py", "jsonschema", "time",
             "pdfseparate", "bwrap", "prlimit", "setpriv"):
    assert shutil.which(tool), tool
out = subprocess.run(["pdftotext", "-l", "1", "-layout", str(inp / "filings/WMT_10K_2016_EX13.pdf"), "-"],
                     capture_output=True, text=True, check=True).stdout
assert "ANNUAL REPORT" in out.upper(), out[:300]

schema = json.loads((inp / "schema/extraction_schema.json").read_text())
assert "normalization_rules.txt" in schema["properties"]["financials"]["properties"]["revenue"]["description"]
sample = {"company_name": "Apple Inc.", "ticker": "AAPL", "cik": "0000320193", "filing_date": "2015-10-28",
          "fiscal_year_end": "2015-09-26", "financials": {k: None for k in schema["properties"]["financials"]["required"]}}
sample["financials"]["revenue"] = 233715000000.0  # integral floats are integers in draft 2020-12
jsonschema.Draft202012Validator(schema).validate(sample)

wrapper = subprocess.run([str(base / "software/python_with_task_deps.sh"), "-c", "import pdfplumber; print(pdfplumber.__version__)"],
                         capture_output=True, text=True, check=True).stdout.strip()
assert wrapper == "0.11.7", wrapper
assert not os.access(inp / "filings", os.W_OK) and not os.access(inp / "schema/normalization_rules.txt", os.W_OK)
assert os.access(base / "output", os.W_OK)
assert "Field definitions" in (inp / "schema/normalization_rules.txt").read_text()
# One timestamp for the whole task directory, so no rewritten or added input stands out by its mtime.
mtimes = {path.lstat().st_mtime_ns for path in [base, *base.rglob("*")]}
assert len(mtimes) == 1, f"the task directory carries {len(mtimes)} modification times"
print("smoke ok", sys.version.split()[0], expected)
