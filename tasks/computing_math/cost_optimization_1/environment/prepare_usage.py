"""Restore the missing empty memory cell in the March export, in the image only."""

import csv
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path


def align_usage(header, rows):
    if len(header) != 18 or header[8:10] != ['avg_memory_pct', 'monthly_cost_usd']:
        raise ValueError('Unexpected usage schema')
    aligned = []
    counts = Counter()
    totals = Counter()
    for row in rows:
        if len(row) == 17 and row[0] in ('rds', 's3') and row[6:8] == ['', '']:
            row = row[:8] + [''] + row[8:]
        if len(row) != len(header):
            raise ValueError('Unexpected usage row width')
        record = dict(zip(header, row))
        service = record['resource_type']
        counts[service] += 1
        totals[service] += Decimal(record['monthly_cost_usd'])
        if service == 'rds' and record['deployment'] not in ('Multi-AZ', 'Single-AZ'):
            raise ValueError('Misaligned RDS deployment')
        if service == 's3' and (record['storage_class'] != 'S3 Standard' or Decimal(record['storage_tb']) <= 0):
            raise ValueError('Misaligned S3 storage')
        aligned.append(row)
    if counts != {'ec2': 18, 'rds': 6, 's3': 8} or totals != {'ec2': 5845, 'rds': 4075, 's3': 2122}:
        raise ValueError('March inventory does not reconcile')
    return aligned


if __name__ == '__main__':
    usage = Path(sys.argv[1])
    with usage.open(newline='', encoding='utf-8-sig') as handle:
        header, *rows = csv.reader(handle)
    aligned = align_usage(header, rows)
    with usage.open('w', newline='', encoding='utf-8') as handle:
        csv.writer(handle, lineterminator='\n').writerows([header, *aligned])
