"""Offline monitor and score regressions: python -B task/tests/test_monitors.py."""

import copy
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parent / 'isa'))
import evaluate
import scoring
from monitor_checks import DETAIL_LIMIT, monitor_report, targets_at


def readings():
    stations = [dict(monitor=f'DBC{number}', xyz_m=[number, 0., 6.5], u_m=[0., 0., -.09])
                for number in range(1, 11)]
    profiles = []
    for number in range(1, 11):
        for height, value, owner in (
            (-26.5, [.01, 0., -.002], 1), (-5., [.035, 0., -.003], 1),
            (-5., [.035, 0., -.003], 2), (6.5, [.02, 0., -.004], 2),
            (6.5, [.018, 0., -.007], 3), (7., [.0181, .0001, -.007], 3),
        ):
            profiles.append(dict(monitor=f'CX{number}', xyz_m=[number, 1., height], u_m=value,
                                 element_ids=[10 * number + owner]))
    return dict(stations=stations, profiles=profiles)


def serialize(table, suffix):
    if suffix == '.json':
        return json.dumps(table)
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter='\t' if suffix == '.tsv' else ',')
    writer.writerow(['monitor', 'x_m', 'y_m', 'z_m', 'ux_mm', 'uy_mm', 'uz_mm'])
    for group in ('stations', 'profiles'):
        for row in table[group]:
            writer.writerow([row['monitor'], *row['xyz_m'], *(value * 1000 for value in row['u_m'])])
    return stream.getvalue()


def score_case(table, suffix='.json', delivered=None, reference=None):
    reference = reference or readings()
    reference = dict(reference, **scoring.raw_maxima(reference))
    magnitudes = {case: scoring.raw_maxima(reference) for case in scoring.CASES}
    answer = scoring.reference_answer(magnitudes)[0]
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
        root = Path(folder)
        (root / 'answer.json').write_text(json.dumps(answer))
        summary = ['case_label,support_position_m,max_settlement_mm,max_disp_mm']
        replay, native = {'cases': {}}, {'cases': {}}
        for position, case in enumerate(scoring.CASES):
            values = magnitudes[case]
            summary.append(f"{case},{position},{values['max_settlement_mm']},{values['max_disp_mm']}")
            raw_dir = root / evaluate.MODEL / 'results' / case
            raw_dir.mkdir(parents=True)
            name = 'independent_monitors.json' if suffix == '.json' else 'monitoring' + suffix
            (raw_dir / name).write_text(serialize(table if position == 2 else reference, suffix))
            replay_dir = root / 'replay' / case
            replay_dir.mkdir(parents=True)
            (replay_dir / 'independent_monitors.json').write_text(json.dumps(reference))
            replay['cases'][case] = {'directory': str(replay_dir)}
            native['cases'][case] = dict(native_result_read=True, handoff={},
                                        observations=delivered if position == 2 and delivered else reference)
        (root / 'case_summary.csv').write_text('\n'.join(summary))
        (root / 'replay.json').write_text(json.dumps(replay))
        (root / 'native.json').write_text(json.dumps(native))
        result = evaluate.score(root, root / 'replay.json', root / 'native.json', root / 'score.json')
    return scoring.judged_score(result, dict.fromkeys(scoring.REQUIRED_IMAGES, True),
                                dict.fromkeys(result['presentation_checks']['memo'], True))


class MonitorTests(unittest.TestCase):
    def test_equivalent_sampling_and_formats(self):
        native = readings()
        extra = copy.deepcopy(native['profiles'][-1])
        extra.update(xyz_m=[10, 1., 6.75], u_m=[.01805, .00005, -.007])
        table = copy.deepcopy(native)
        table['profiles'].append(extra)
        table['stations'].reverse()
        table['profiles'].reverse()
        for rows in native.values():
            rows.reverse()
        for suffix in ('.csv', '.tsv', '.json'):
            parsed = scoring.normalize_monitor_table(serialize(table, suffix), suffix)
            self.assertTrue(monitor_report(parsed, native)['passed'])
            record = score_case(parsed, suffix, reference=native)
            self.assertEqual(record['score'], 1)
            self.assertEqual(record['engineering_components']['summary'], .08)

    def test_interpolation_preserves_owners_not_order(self):
        rows = [row for row in readings()['profiles'] if row['monitor'] == 'CX5']
        for ordered in (rows, rows[::-1], rows[2:] + rows[:2]):
            for height, expected in ((6.75, [.01805, .00005, -.007]), (0.75, [.0275, 0., -.0035])):
                candidates = targets_at(ordered, height)
                self.assertEqual(len(candidates), 1)
                for actual, value in zip(candidates[0][0], expected):
                    self.assertAlmostEqual(actual, value)
                owners = [set(row['element_ids']) for row in candidates[0][1]]
                self.assertTrue(owners[0] & owners[1])
        staggered = [dict(xyz_m=[0, 0, height], u_m=[value, 0, 0], element_ids=[owner])
                     for height, value, owner in ((0, 0, 1), (2, .002, 1), (1, .01, 2), (3, .012, 2))]
        for height in (1, 1.5):
            targets = targets_at(staggered[::-1], height)
            self.assertEqual(len(targets), 2)
            for value, expected in zip(sorted(float(row[0][0]) for row in targets),
                                       (height*.001, .009 + height*.001)):
                self.assertAlmostEqual(value, expected)

    def test_wrong_trace_and_component_mix_fail(self):
        for height, motion in ((6.75, [.01905, .00005, -.0055]), (6.5, [.02, 0., -.007])):
            table = readings()
            table['profiles'].append(dict(monitor='CX5', xyz_m=[5., 1., height], u_m=motion))
            record = score_case(table)
            self.assertEqual(record['score'], .992)
            checks = record['delivery_checks']['monitor_comparisons']['pos_2m']['raw']
            self.assertTrue(checks['quantities']['max_settlement_mm']['passed'])
            finding = checks['quantities']['max_disp_mm']['findings'][0]
            self.assertEqual(finding['monitor'], 'CX5')
            self.assertEqual(finding['xyz_m'][2], height)
            self.assertTrue(finding['failed_components'])
            self.assertTrue(finding['reference_rows'])

    def test_component_threshold_and_native_diagnostics(self):
        for error, expected_score in ((.000299999, 1), (.000300001, .992)):
            table = readings()
            table['profiles'][0]['u_m'][2] += error
            record = score_case(table)
            self.assertEqual(record['score'], expected_score)
            if expected_score < 1:
                detail = record['delivery_checks']['monitor_comparisons']['pos_2m']['raw']
                finding = detail['quantities']['max_disp_mm']['findings'][0]
                self.assertEqual(finding['failed_components'], ['uz'])
                self.assertEqual(finding['tolerance_mm'][2], .3)
                self.assertAlmostEqual(finding['residual_mm'][2], error * 1000)
        record = score_case(readings(), delivered=table)
        self.assertEqual(record['score'], .928)
        self.assertFalse(record['delivery_checks']['monitor_comparisons']['pos_2m']['native']['passed'])
        self.assertEqual(record['engineering_components']['summary'], .08)

    def test_geometry_and_missing_peak(self):
        for shift, passes in ((.0000009, True), (.0000011, False)):
            table = readings()
            table['profiles'][0]['xyz_m'][0] += shift
            self.assertEqual(monitor_report(table, readings())['passed'], passes)
        for height in (-5., 7.):
            table = readings()
            table['profiles'] = [row for row in table['profiles']
                                 if row['monitor'] != 'CX5' or row['xyz_m'][2] != height]
            record = score_case(table)
            self.assertEqual(record['score'], .992)
            self.assertEqual(record['comparison_checks']['summary_quantities']['pos_2m'],
                             {'max_settlement_mm': True, 'max_disp_mm': False})

    def test_settlement_mismatch_preserves_wall_credit(self):
        table = readings()
        table['stations'][0]['u_m'][2] += .005
        record = score_case(table)
        self.assertEqual(record['score'], .992)
        self.assertEqual(record['numeric_subscore'], .5)
        self.assertEqual(record['comparison_checks']['summary_quantities']['pos_2m'],
                         {'max_settlement_mm': False, 'max_disp_mm': True})

    def test_bounded_details_preserve_failure_count(self):
        table = readings()
        for _ in range(DETAIL_LIMIT + 3):
            row = copy.deepcopy(table['profiles'][0])
            row['u_m'][2] += .004
            table['profiles'].append(row)
        result = monitor_report(table, readings())['quantities']['max_disp_mm']
        self.assertFalse(result['passed'])
        self.assertEqual(result['failure_count'], DETAIL_LIMIT + 3)
        self.assertEqual(result['omitted_findings'], 3)

    def test_all_mismatches_and_malformed_work(self):
        table = readings()
        for row in table['profiles']:
            if row['monitor'] in ('CX5', 'CX6'):
                row['u_m'][2] += .004
        result = monitor_report(table, readings())
        findings = result['quantities']['max_disp_mm']['findings']
        self.assertEqual({row['monitor'] for row in findings}, {'CX5', 'CX6'})
        self.assertEqual(len(findings), 12)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        for profiles in (None, [], [{'monitor': 'CX5', 'u_m': []}], [{'monitor': 'unknown'}]):
            table['profiles'] = profiles
            result = monitor_report(table, readings())
            self.assertTrue(result['quantities']['max_settlement_mm']['passed'])
            self.assertFalse(result['quantities']['max_disp_mm']['passed'])
        native = readings()
        native['stations'] = []
        with self.assertRaisesRegex(ValueError, 'Evaluator extraction'):
            monitor_report(readings(), native)


if __name__ == '__main__':
    unittest.main()
