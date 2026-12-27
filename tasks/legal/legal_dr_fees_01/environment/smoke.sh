#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME and no network: the task directory
# carries a single modification time; cases.json lists case_1 to case_11; python3 is the one
# /opt/python 3.12; PyMuPDF 1.26.6 and pypdf 6.4.2 import and read every staged PDF, whose hashes
# match document_manifest.json; PyMuPDF's table finder reads doc_02's schedule; the task's
# software/python3.12 entry point runs that Python; Poppler's pdftotext and pdftoppm and the
# pymupdf command work. Any failure fails the build.
set -euo pipefail
base=$1
HOME=$(mktemp -d)
export HOME
trap 'rm -rf "$HOME"' EXIT
docs=$base/input/documents

test "$(find "$base" -printf '%T@\n' | sort -u | wc -l)" = 1 || { echo "task directory carries more than one mtime" >&2; exit 1; }
test "$(python3 -c 'import sys; print(sys.prefix, sys.version_info[:2])')" = "/opt/python (3, 12)"
python3 - "$base" <<'PY'
import hashlib
import json
import re
import sys
from pathlib import Path

import fitz
import pypdf

assert fitz.VersionBind == "1.26.6", fitz.VersionBind
assert pypdf.__version__ == "6.4.2", pypdf.__version__
base = Path(sys.argv[1])
cases = json.loads((base / "input/cases.json").read_text())["cases"]
assert [c["case_id"] for c in cases] == [f"case_{n}" for n in range(1, 12)], cases
documents = json.loads((base / "input/document_manifest.json").read_text())["documents"]
assert len(documents) == 8, len(documents)
for d in documents:
    path = base / "input" / d["relative_path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == d["sha256"], path
    by_fitz = "".join(page.get_text() for page in fitz.open(path))
    by_pypdf = "".join(page.extract_text() or "" for page in pypdf.PdfReader(path).pages)
    assert "仲裁" in by_fitz and "仲裁" in by_pypdf, path
    if d["document_id"] == "doc_08":
        assert "第三条适用范围" in re.sub(r"\s+", "", by_pypdf), "doc_08 scope article"
schedule = base / "input" / next(d["relative_path"] for d in documents if d["document_id"] == "doc_02")
tables = fitz.open(schedule)[0].find_tables().tables
assert len(tables) == 1 and len(tables[0].extract()) > 20, "doc_02 table"
print("PyMuPDF", fitz.VersionBind, "pypdf", pypdf.__version__, "read", len(documents), "PDFs")
PY
"$base/software/python3.12" -c 'import sys, fitz, pypdf; assert sys.prefix == "/opt/python"; print("software/python3.12 ->", sys.executable, sys.version.split()[0])'
pdftotext -layout "$docs/《北京仲裁委员会案件收费标准》.pdf" - | grep -q 仲裁员报酬
pdftoppm -r 40 -png -f 1 -l 1 "$docs/《北京仲裁委员会调仲对接快速程序规则案件收费标准》.pdf" "$HOME/page"
test -s "$HOME/page-1.png"
pymupdf gettext -pages 1 -output "$HOME/doc08.txt" "$docs/《北京仲裁委员会调仲对接快速程序规则》.pdf"
grep -q 调仲对接快速程序规则 "$HOME/doc08.txt"
echo "smoke test passed"
