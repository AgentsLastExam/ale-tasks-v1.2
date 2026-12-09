#!/usr/bin/env bash
# Reference solution, run live: solve.py reads the fee tables and the fee rules out of the staged
# PDFs (PyMuPDF), the fast procedure's scope article (pypdf) and cases.json, computes the 33
# amounts and writes the deliverable. It runs through the task's own software/python3.12 entry point.
set -euo pipefail
base=/media/user/data/agenthle/legal/legal_dr_fees_01/base
here=$(cd "$(dirname "$0")" && pwd)
"$base/software/python3.12" -c 'import sys, fitz, pypdf; print(sys.executable, sys.version.split()[0], "PyMuPDF", fitz.VersionBind, "pypdf", pypdf.__version__)'
"$base/software/python3.12" "$here/solve.py" "$base"
