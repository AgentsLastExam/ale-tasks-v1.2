"""Render a static copy in Calc. Unique text colors identify individual cells in the PDF."""

from collections import defaultdict
from copy import copy
from numbers import Real
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata

import pymupdf
from openpyxl.formatting.formatting import ConditionalFormattingList


def _compact(text):
    return ''.join(unicodedata.normalize('NFKC', text).casefold().split())


def _marked_format(number_format):
    return re.sub(r'\[(?:Black|Blue|Cyan|Green|Magenta|Red|White|Yellow|Color\s*\d+)\]',
                  '', number_format, flags=re.I)


def _row_clipped(sheet, cell, last_row):
    height = 0
    for row in range(cell.row, last_row + 1):
        dimension = sheet.row_dimensions.get(row)
        if dimension is None or dimension.height is None:
            return False
        if not dimension.hidden:
            height += dimension.height
    return height < 0.7 * (cell.font.sz or sheet.parent._fonts[0].sz or 11)


def _print_copy(sheet, values, markers, destination):
    """Consume the in-memory workbook after scoring. Never send formulas or links to Calc."""
    book = sheet.parent
    for title in book.sheetnames:
        if title != sheet.title:
            del book[title]
    book.active = 0
    book.defined_names.clear()
    book._external_links.clear()
    sheet.defined_names.clear()
    sheet.tables.clear()
    sheet._pivots.clear()
    sheet._images.clear()
    sheet._charts.clear()
    sheet.data_validations = None
    sheet.conditional_formatting = ConditionalFormattingList()
    for cell in sheet._cells.values():
        if cell.data_type == 'f':
            value = values.get((sheet.title, cell.coordinate))
            cell.value = float(value) if isinstance(value, Real) else 'N/A'
        if cell.hyperlink:
            cell.hyperlink = None
        if cell.comment:
            cell.comment = None
        if cell.coordinate in markers:
            font = copy(cell.font)
            font.color = f'FF{markers[cell.coordinate]:06X}'
            cell.font = font
            cell.number_format = _marked_format(cell.number_format)
    book.save(destination)


def assess_print(sheet, values, required):
    """Return cell-specific visibility diagnostics; None denotes a value rather than a label."""
    markers = {address: 0x173D00 + index for index, address in enumerate(required)}
    texts = defaultdict(list)
    sizes = defaultdict(list)
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder).resolve()
        workbook = directory / 'report.xlsx'
        _print_copy(sheet, values, markers, workbook)
        subprocess.run(
            ['libreoffice', f'-env:UserInstallation={(directory / "profile").as_uri()}',
             '--headless', '--convert-to', 'pdf:calc_pdf_Export', '--outdir', folder, str(workbook)],
            check=True, capture_output=True, timeout=100,
        )
        with pymupdf.open(directory / 'report.pdf') as document:
            pages = len(document)
            for page in document:
                for block in page.get_text('dict', flags=pymupdf.TEXTFLAGS_TEXT)['blocks']:
                    for line in block.get('lines', ()):
                        for span in line['spans']:
                            if span['text'].strip():
                                texts[span['color']].append(span['text'])
                                sizes[span['color']].append(span['size'])

    last_rows = {span.start_cell.coordinate: span.max_row for span in sheet.merged_cells.ranges}
    unreadable = []
    minimum = None
    for address, target in required.items():
        color = markers[address]
        printed = _compact(''.join(texts[color]))
        cell = sheet[address]
        value = cell.value
        hidden_number = (target is None and isinstance(value, Real) and value != 0
                         and not any(char.isdigit() for char in printed))
        if (not printed or (target and _compact(target) not in printed) or printed.startswith('###')
                or hidden_number or _row_clipped(sheet, cell, last_rows.get(address, cell.row))):
            unreadable.append(address)
        if sizes[color]:
            size = round(min(sizes[color]), 1)
            minimum = size if minimum is None else min(minimum, size)
            if size < 6 and address not in unreadable:
                unreadable.append(address)
    return {'pages': pages, 'unreadable': unreadable, 'smallest_print_pt': minimum}
