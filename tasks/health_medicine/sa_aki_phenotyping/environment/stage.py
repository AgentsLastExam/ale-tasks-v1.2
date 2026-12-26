"""Apply the two control edits to the image copies, not to the source archives."""

import csv
import gzip
import io
import sys
from datetime import datetime, timedelta
from pathlib import Path


def cultures(rows):
    original = datetime(2112, 11, 25, 1, 18)
    shifted = datetime(2112, 11, 17, 7, 51)
    moved = set()
    removed = set()
    result = []
    for row in rows:
        if row['subject_id'] == '20000104' and row['spec_type_desc'] == 'BLOOD CULTURE':
            if datetime.fromisoformat(row['charttime']) != original:
                raise ValueError('Unexpected blood culture collection time')
            moved.add(row['micro_specimen_id'])
            row['charttime'] = str(shifted)
            row['chartdate'] = str(shifted.date()) + row['chartdate'][10:]
            if row['storetime']:
                stored = datetime.fromisoformat(row['storetime']) + (shifted - original)
                row['storetime'] = str(stored)
                if row['storedate']:
                    row['storedate'] = str(stored.date()) + row['storedate'][10:]
            elif row['storedate']:
                stored = datetime.fromisoformat(row['storedate']) - timedelta(days=8)
                row['storedate'] = str(stored.date()) + row['storedate'][10:]
        if row['subject_id'] == '20000011' and '2188-11-02' <= (row['charttime'] or row['chartdate']) < '2188-11-10':
            removed.add(row['micro_specimen_id'])
            continue
        result.append(row)
    if len(moved) != 1 or len(removed) != 4:
        raise ValueError('Unexpected control specimen counts')
    if any(row['micro_specimen_id'] in removed for row in result):
        raise ValueError('Incomplete specimen removal')
    positions = [index for index, row in enumerate(result) if row['subject_id'] == '20000104']
    ordered = sorted((result[index] for index in positions), key=lambda row: row['charttime'] or row['chartdate'])
    for index, row in zip(positions, ordered):
        result[index] = row
    return result


def creatinine(rows, item):
    matches = [row for row in rows if row['subject_id'] == '20000011' and row['itemid'] == item
               and row['charttime'] == '2188-11-06 17:31:00']
    if len(matches) != 1 or float(matches[0]['valuenum']) != 0.66:
        raise ValueError(f'Unexpected control measurement for item {item}')
    matches[0].update(value='1.08', valuenum='1.08')
    return rows


def update(path, transform, *args):
    with gzip.open(path, 'rt', newline='', encoding='utf-8') as source:
        reader = csv.DictReader(source)
        rows = transform(list(reader), *args)
    with gzip.GzipFile(path, 'wb', mtime=0) as compressed:
        with io.TextIOWrapper(compressed, newline='', encoding='utf-8') as target:
            writer = csv.DictWriter(target, reader.fieldnames, lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


def stage(root):
    update(root / 'hosp/microbiologyevents.csv.gz', cultures)
    update(root / 'hosp/labevents.csv.gz', creatinine, '50912')
    update(root / 'icu/chartevents.csv.gz', creatinine, '220615')


if __name__ == '__main__':
    stage(Path(sys.argv[1]))
