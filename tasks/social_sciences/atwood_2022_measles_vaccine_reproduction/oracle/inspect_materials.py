"""Extract local paper evidence and record the staged data's structure."""
import json
import os
from pathlib import Path
import subprocess

import pandas as pd

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "output"
RAW = OUT / "archive/Replication_Files/raw_data"


def main():
    reader = pd.io.stata.StataReader(
        RAW / "longrun_20002017_acs.dta", convert_categoricals=False
    )
    sample = reader.read(5)
    print("ACS sample:\n", sample.to_string(), flush=True)
    print("ACS variable storage:\n", sample.dtypes.to_string(), flush=True)
    print("ACS observations:", reader._nobs, flush=True)
    reader.close()
    rates = pd.read_stata(RAW / "case_counts_population.dta", convert_categoricals=False)
    print("Rate sample:\n", rates.head().to_string(), flush=True)
    print("Rate variable storage:\n", rates.dtypes.to_string(), flush=True)
    print("Rate state/year counts:\n", rates.groupby("statefip").year.agg(["min", "max", "count"]).to_string(), flush=True)
    print("Versions:", pd.__version__, flush=True)
    evidence = OUT / "paper_evidence"
    evidence.mkdir(exist_ok=True)
    for page in range(11, 22):
        prefix = evidence / f"page_{page:02d}"
        subprocess.run(
            ["pdftoppm", "-f", str(page), "-l", str(page), "-r", "130",
             "-singlefile", "-png", str(BASE / "input/paper.pdf"), str(prefix)],
            check=True, capture_output=True,
        )
        subprocess.run(
            ["tesseract", str(prefix) + ".png", str(prefix)],
            check=True, capture_output=True,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
        text = prefix.with_suffix(".txt").read_text()
        print(f"OCR page {page}: {text[:90]!r}", flush=True)
        if "Vaccination effect" in text and ("TABLE 2" in text.upper()):
            print("FOUND TABLE 2:\n", text, flush=True)
            (OUT / "paper_table2_location.json").write_text(
                json.dumps({"pdf_page": page, "ocr_file": str(prefix.with_suffix(".txt").relative_to(BASE)),
                            "image_file": str(prefix.with_suffix(".png").relative_to(BASE))}, indent=2) + "\n"
            )
            break


if __name__ == "__main__":
    main()
