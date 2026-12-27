"""Build-time smoke test, run as the agent with a scratch HOME: the routes a solver takes work offline.

usage: python smoke_test.py <task base dir>
"""

import csv
import os
import re
import subprocess
import sys
from pathlib import Path

base = Path(sys.argv[1])
inp = base / "input"
home = Path(os.environ["HOME"])
home.mkdir(parents=True, exist_ok=True)


def run(*cmd: str) -> str:
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise SystemExit(f"{cmd} failed: {done.stderr[-2000:]}")
    return done.stdout + done.stderr


# The wrapper the instruction names runs the system Python with the lock's pandas.
out = run("bash", str(base / "software/python_cost_optimization.sh"), "-c",
          "import sys, numpy, pandas, PIL; print(sys.version.split()[0], numpy.__version__, "
          "pandas.__version__, PIL.__version__); "
          f"print(len(pandas.read_csv({str(inp / 'resource_usage.csv')!r})))")
print("wrapper:", out.strip())
versions, rows = out.split()[:4], out.split()[4]
assert versions[0].startswith("3.12.") and versions[1:] == ["2.4.4", "2.3.3", "12.2.0"], versions
assert rows == "32", rows
with (inp / "resource_usage.csv").open(newline="") as handle:
    header, *records = csv.reader(handle)
assert len(header) == 18 and all(len(row) == len(header) for row in records)
assert len({row[header.index("resource_id")] for row in records}) == 32

# Pillow crops and enlarges the dashboard's "Additional Findings (Image-Only)" table.
from PIL import Image  # noqa: E402

image = Image.open(inp / "aws_billing_dashboard.png")
assert image.size == (1338, 1652), image.size
crop = image.crop((0, 1090, 1338, 1300))
crop = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
crop.save(home / "findings.png")

# ImageMagick identifies and converts the same image.
info = run("identify", str(inp / "aws_billing_dashboard.png"))
assert "PNG 1338x1652" in info, info
run("convert", str(inp / "aws_billing_dashboard.png"), "-crop", "1338x210+0+1090", "-resize", "300%",
    str(home / "findings-im.png"))
info = run("identify", str(home / "findings-im.png"))
assert "PNG 4014x630" in info, info

# Tesseract with its English data reads the three dashboard-only findings (the CloudWatch log
# group's name wraps after "old-" in its table cell).
print(run("tesseract", "--version").splitlines()[0])
text = run("tesseract", str(home / "findings.png"), "stdout", "--psm", "6")
flat = re.sub(r"\s+", " ", text)
for needle in ("nat-gw-prod-01", "eip-unused-3", "cw-loggroup-/aws/lambda/old-", "$425/mo", "$3.65/mo",
               "$115/mo", "Projected: $95/mo", "Projected: $5/mo"):
    assert needle in flat, (needle, flat)
print("tesseract: the three findings read")
print("smoke test passed")
