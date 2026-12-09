"""Blank the SHIFTX/SHIFTY cards of v1.1's visible FLT files (build step).

v1.1 wrote each exposure's true registration shift into its FITS header, so the alignment
answer could be read instead of measured. Each such 80-byte card becomes a blank card; the
header keeps its size and every other byte.
usage: blank_shift_keywords.py <file.fits>...
"""
import sys
from pathlib import Path

for name in sys.argv[1:]:
    path = Path(name)
    data = bytearray(path.read_bytes())
    end = data.index(b"END" + b" " * 77)
    for start in range(0, end, 80):
        if bytes(data[start:start + 8]) in (b"SHIFTX  ", b"SHIFTY  "):
            data[start:start + 80] = b" " * 80
    if b"SHIFTX" in data[:end] or b"SHIFTY" in data[:end]:
        raise SystemExit(f"{path}: shift keywords remain")
    path.write_bytes(bytes(data))
