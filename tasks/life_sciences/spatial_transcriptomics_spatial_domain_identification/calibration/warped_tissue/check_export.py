"""Establish the source of the archived projection without changing the bundle."""

import csv
import hashlib
import math
import sys
from pathlib import Path


def check_export(positions, output):
    with positions.open() as handle:
        tissue = {row['barcode']: (float(row['pxl_col_in_fullres']), float(row['pxl_row_in_fullres']))
                  for row in csv.DictReader(handle)}
    columns, rows = zip(*tissue.values())
    left, top = min(columns), min(rows)
    width, height = max(columns) - left, max(rows) - top
    with output.open() as handle:
        for row in csv.DictReader(handle):
            column, position = tissue.pop(row['barcode'])
            horizontal = (column - left) / width
            vertical = (position - top) / height
            first = 10 * horizontal + 0.5 * math.sin(math.tau * vertical)
            second = 10 * vertical + 0.5 * math.sin(math.tau * horizontal)
            if (round(first, 5), round(second, 5)) != (float(row['UMAP1']), float(row['UMAP2'])):
                raise ValueError('Archived coordinates do not match the tissue transform')
    if tissue:
        raise ValueError('Missing barcodes')
    print(Path(__file__).read_text())
    print('Verified every exported row of', output.name, hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == '__main__':
    check_export(Path(sys.argv[1]), Path(sys.argv[2]))
