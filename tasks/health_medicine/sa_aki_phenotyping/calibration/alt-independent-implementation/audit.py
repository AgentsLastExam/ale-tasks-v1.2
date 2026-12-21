"""Reconcile the independent calibration's selected timestamps with the raw stay intervals."""

import csv
import gzip
import sys
from datetime import datetime, timedelta
from pathlib import Path


def audit(stays, decisions, cohort):
    intervals = {row['stay_id']: row for row in stays}
    included = set()
    for row in decisions:
        stay = intervals.pop(row['stay_id'])
        if row['subject_id'] != stay['subject_id']:
            raise ValueError('Stay and subject disagree')
        start = datetime.fromisoformat(stay['intime'])
        stop = datetime.fromisoformat(stay['outtime'])
        onset = datetime.fromisoformat(row['sepsis_onset']) if row['sepsis_onset'] else None
        injury = datetime.fromisoformat(row['aki_time']) if row['aki_time'] else None
        if onset:
            paired = min(datetime.fromisoformat(row['antibiotic_time']), datetime.fromisoformat(row['culture_time']))
            if onset != paired or onset != datetime.fromisoformat(row['suspected_infection_time']):
                raise ValueError('Incorrect index clock')
        for event in (onset, injury):
            if event and not start <= event < stop:
                raise ValueError('Onset outside its ICU stay')
        qualifies = onset and injury and timedelta(0) <= injury - onset <= timedelta(days=7)
        if row['included'] != ('yes' if qualifies else 'no'):
            raise ValueError('Inconsistent stay decision')
        if qualifies:
            included.add(row['subject_id'])
    if intervals or included != {row['subject_id'] for row in cohort}:
        raise ValueError('Incomplete stay audit or inconsistent patient list')


if __name__ == '__main__':
    report = Path(sys.argv[2])
    with (gzip.open(sys.argv[1], 'rt') as stays,
          (report / 'per_stay.csv').open() as decisions,
          (report / 'sa_aki_patients.csv').open() as cohort):
        audit(csv.DictReader(stays), csv.DictReader(decisions), csv.DictReader(cohort))
