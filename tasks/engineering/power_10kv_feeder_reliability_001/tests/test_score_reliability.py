"""Offline boundary checks using a synthetic comparison fixture, not a feeder solution."""

import copy
import json
import unittest

from orbit_verify import read_result
from score_reliability import (
    COEFFICIENT_FIELDS, SCALAR_FIELDS, TABLE_FIELDS, score_submission, validate_reference,
)


COMBINED = {'SAIFI', 'SAIDI_h', 'SAIDI_min', 'CAIDI_h', 'CAIDI_min', 'ASAI'}


def comparison_fixture():
    reference = dict.fromkeys(sorted(SCALAR_FIELDS), 1)
    reference.update(feeder='Example', N_T=50, ASAI=0.998123)
    reference['data_quality'] = {
        'assessment_scope': 'recorded_line_exposure_subtotal',
        'line_exposure_complete': False,
        'missing_length_line_ids': ['unknown'],
        'missing_length_count': 1,
        'recorded_length_km_by_type': {'overhead': 0, 'cable': 49},
        'full_feeder_point_estimate_available': False,
    }
    reference['missing_exposure_terms'] = [
        dict(line_id='unknown', line_type='cable', **dict.fromkeys(COEFFICIENT_FIELDS, 1))
    ]
    for table, fields in TABLE_FIELDS.items():
        rows = []
        for index in range(90 if table == 'device_fault_rows' else 50):
            section = f'section{index % 50}'
            row = dict.fromkeys(sorted(fields), 1)
            row.update(name=section, section=section)
            if table == 'device_fault_rows':
                row.update(name=f'breaker{index}', type='switch')
            elif index == 0:
                row['length_km'] = 0
            rows.append(row)
        reference[table] = rows
    reference['scheduled_rows'][-1]['lambda_N_r'] = 30
    return reference


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.reference = comparison_fixture()
        validate_reference(self.reference)
        self.delivery = copy.deepcopy(self.reference)

    def check(self, reward, correct, total=1577, gate=True):
        report = score_submission(self.delivery, self.reference)
        report['reward'] = report.pop('score')
        result = read_result(json.dumps({'reward': report['reward']}), json.dumps(report))
        self.assertEqual(result['reward'], reward)
        self.assertEqual(result['gate_passed'], gate)
        self.assertEqual(result['correct_leaves'], correct)
        self.assertEqual(result['total_leaves'], total)
        self.assertEqual(result['leaf_score'], correct / total)
        return result

    def test_complete_alternative(self):
        self.delivery['N_T'] = 50.0
        for table in TABLE_FIELDS:
            self.delivery[table].reverse()
            for row in self.delivery[table]:
                row['section'] = int(row['section'][7:])
                row['name'] = ' ' + row['name'] + ' '
        result = self.check(1, 1577)
        self.assertEqual(result['issue_count'], 0)
        self.assertEqual(result['missed_scalars'], [])
        for table in result['table_matches'].values():
            self.assertEqual(table['fully_matched_rows'], table['required_rows'])

    def test_omitted_indices(self):
        for field in COMBINED:
            del self.delivery[field]
        self.assertEqual(set(self.check(0.99, 1571)['missed_scalars']), COMBINED)

    def test_missing_major_scheduled_row(self):
        self.delivery['scheduled_rows'].pop()
        result = self.check(0.99, 1571)
        self.assertEqual(result['table_matches']['scheduled_rows'], {
            'correct_leaves': 294, 'total_leaves': 300, 'fully_matched_rows': 49,
            'required_rows': 50, 'submitted_rows': 49,
        })

    def test_extra_scheduled_row(self):
        rows = self.delivery['scheduled_rows']
        rows.append(rows[-1].copy())
        self.check(0.99, 1577, 1583)

    def test_single_availability_miss(self):
        self.delivery['ASAI'] = 0.99812
        self.assertEqual(self.check(0.99, 1576)['missed_scalars'], ['ASAI'])

    def test_numeric_types(self):
        self.delivery['N_T'] = '50'
        self.delivery['device_fault_rows'][0]['device_count'] = True
        self.delivery['scheduled_rows'][0]['length_km'] = False
        self.delivery['fault_rows'][0]['lambda_N'] = '1'
        result = self.check(0.99, 1573)
        self.assertEqual(result['missed_scalars'], ['N_T'])
        for table in result['table_matches'].values():
            self.assertEqual(table['fully_matched_rows'], table['required_rows'] - 1)

    def test_gate_still_overrides_complete_leaves(self):
        self.delivery['missing_exposure_terms'][0]['SAIFI_F_per_km'] = True
        self.assertEqual(self.check(0, 1577, gate=False)['gate_issue_count'], 1)

    def test_high_partial_credit_with_wrong_assignments(self):
        for row in self.delivery['device_fault_rows'][:49]:
            row['section'] = 'unassigned'
        result = self.check(0.97, 1528)
        self.assertEqual(result['table_matches']['device_fault_rows']['fully_matched_rows'], 41)
        self.assertEqual(result['missed_scalars'], [])


if __name__ == '__main__':
    unittest.main()
