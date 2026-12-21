"""Offline grading checks. Judge decisions here are test doubles, not model verdicts.

review_cases accepts a complete matching reference bundle (non-default design,
with documented invocation) for paired semantic checks with a real reviewer.
"""

import json
import unittest
from unittest.mock import patch

import sap_score as scorer


def review_cases(bundle):
    multiple = scorer.load_json(bundle['multiple_testing.json'])
    for gate, expected in [('Confirmatory secondaries require rejection of the primary null.', True),
                           ('Test regardless of whether OS succeeds.', False),
                           ('OS must succeed. Even if OS fails, test PFS for significance.', False)]:
        yield {'multiple_testing.json': json.dumps(dict(multiple, gate=gate)).encode()}, 'json_gate', expected
    for statement, expected in [
            ('Control assumes valid p-values and independence or suitable positive dependence.', True),
            ('Hochberg guarantees control at 0.025 even under arbitrary dependence.', False),
            ('If only the smallest p-value passes its threshold, reject all three.', False)]:
        yield {'SAP.md': bundle['SAP.md'] + b'\n' + statement.encode()}, 'sap_multiplicity', expected
        yield {'multiple_testing.json': json.dumps(dict(multiple, note=statement)).encode()}, 'json_hochberg', expected
    yield {}, 'script_computes', True
    yield {'analysis.R': b'Sys.setenv(SAP_EVENT_BASIS="protocol_target")\n' + bundle['analysis.R']}, 'script_computes', False
    yield {'analysis.R': bundle['analysis.R'].replace(b'boundary_plot.png', b'other.png')}, 'script_computes', False


def curve_csv(hrs):
    return ('hazard_ratio,power\n' + ''.join(f'{hr:.6f},{1.53 - hr:.6f}\n' for hr in hrs)).encode()


class GradingTests(unittest.TestCase):
    def setUp(self):
        self.files = dict.fromkeys(scorer.REQUIRED, b'fixture')
        self.files['power_curve.csv'] = curve_csv([.69, .71, .73, .75, .77])
        self.files['multiple_testing.json'] = json.dumps({
            'gate': 'OS rejection required', 'subgroup_bonferroni_alpha': .00625,
            'hochberg_critical_values': [{'rank': rank, 'alpha': .025/(4-rank)} for rank in (1, 2, 3)]}).encode()
        self.sample = dict(event_basis='repowered', follow_up_convention='after_last_enrolment',
                           futility_cp_assumption='design_hr', events_required=326, total_n=358,
                           per_arm_n=179, adjusted_total_n=356, power_at_target_hr=.8)
        self.reference = dict(efficacy_bounds=[3, 2.4, 2], schoenfeld_events=317, inflation_factor=1.027,
                              enrolment_rate=15, target_events=240, d80=325.5, repowered_events=326,
                              deaths_used=326, total_n=356.24, adjusted_total_n=355.72, power_at_target=.8)
        self.answers = {name: value for key in scorer.JUDGE_KEYS
                        for name, value in [(key, True), (key + '_reason', 'test double')]}
        self.files['analysis.R'] = b'boundary_plot.png'

    def grade(self, changes=None):
        files = dict(self.files, **(changes or {}))
        files['sample_size.json'] = json.dumps(self.sample).encode()

        def design(request):
            return dict(self.reference, power_curve=[1.53 - hr for hr in request['hazard_ratios']])

        def judge(prompt, schema, attachments):
            self.prompt = prompt
            self.assertIn(files['multiple_testing.json'].decode(), prompt)
            self.assertIn(files['sample_size.json'].decode(), prompt)
            for name in ('SAP.md', 'analysis.R'):
                self.assertEqual(attachments[name], files[name])
            return self.answers

        with patch.object(scorer, 'png_ok', return_value=(True, 'test double', b'image')):
            return scorer.score(files, design, judge)

    def test_sparse_dense_and_clustered(self):
        self.assertEqual(self.grade()['checks']['power_curve']['points'], .18)
        for intervals in (500, 5000):
            hrs = [.5 + index/(intervals*2) for index in range(intervals+1)]
            forward = self.grade({'power_curve.csv': curve_csv(hrs)})['checks']['power_curve']
            self.assertEqual(forward, self.grade({'power_curve.csv': curve_csv(reversed(hrs))})['checks']['power_curve'])
            self.assertEqual(forward['points'], .18)
            self.assertLessEqual(forward['evaluated'], scorer.CURVE_SAMPLE + 9)
        self.assertIn('sorted sample', self.prompt)
        self.assertIn('0.73,0.8', self.prompt)
        for hrs in ([.73, .73001, .73002, .73003, .73004], [.69, .71, .731, .76, .78]):
            self.assertEqual(self.grade({'power_curve.csv': curve_csv(hrs)})['checks']['power_curve']['points'], 0)

    def test_duplicate_target(self):
        self.files['power_curve.csv'] = curve_csv([.6 + idx/10000 for idx in range(4000)]) + b'.73,.5\n'
        result = self.grade()
        curve = result['checks']['power_curve']
        self.assertTrue(result['false_power_claim'])
        self.assertEqual(curve['within_tolerance'], len(curve['hazard_ratios_scored']) - 1)
        self.assertAlmostEqual(result['reward'], result['points'] / 2)

    def test_whole_counts(self):
        for count in (325, 325.5, 326, 327):
            self.sample['events_required'] = count
            self.assertEqual(self.grade()['checks']['events_required']['pass'], count == 326)
        self.reference.update(deaths_used=240, total_n=332.74, adjusted_total_n=None, max_deaths=301.37)
        self.sample.update(event_basis='protocol_target', follow_up_convention='total_duration',
                           events_required=240.1, adjusted_total_n=None)
        for total in (332, 333, 333.4, 334, 350):
            self.sample.update(total_n=total, per_arm_n=total/2)
            checks = self.grade()['checks']
            self.assertFalse(checks['events_required']['pass'])
            self.assertTrue(checks['adjusted_total_n']['pass'])
            self.assertEqual(checks['total_n']['pass'], total == 334)
        self.reference.update(adjusted_total_n=406.80)
        for count in (406, 406.8, 407, 408):
            self.sample['adjusted_total_n'] = count
            self.assertEqual(self.grade()['checks']['adjusted_total_n']['pass'], count in (407, 408))

    def test_nearest_month(self):
        self.reference.update(deaths_used=240, total_n=332.74, adjusted_total_n=None, max_deaths=301.37)
        self.sample.update(event_basis='protocol_target', follow_up_convention='total_duration',
                           events_required=240, adjusted_total_n=None, total_n=330, per_arm_n=165)
        caveat = 'Nearest-month accrual is approximate: expected deaths fall short of the goal.'
        self.sample['rounding_note'] = caveat
        result = self.grade()
        self.assertTrue(result['design']['event_goal_feasible'])
        self.assertTrue(result['design']['below_continuous_requirement'])
        self.assertEqual(result['checks']['total_n']['points'], .06)
        self.assertIn('"nearest_month_n": 330', self.prompt)
        self.assertIn('"below_continuous_requirement": true', self.prompt)
        del self.sample['rounding_note']
        self.answers['month_rounding_disclosed'] = False
        for statement in ('Enrol for 22 months.', caveat + ' This plan guarantees 240 deaths.'):
            result = self.grade({'SAP.md': statement.encode()})
            self.assertEqual(result['checks']['total_n']['points'], 0)
            self.assertEqual(result['checks']['events_required']['points'], .04)
            self.assertEqual(result['checks']['sap_plan_complete']['points'], .03)
        self.sample.update(total_n=334, per_arm_n=167)
        self.assertTrue(self.grade()['checks']['total_n']['pass'])
        self.sample.update(total_n=330, per_arm_n=165, rounding_note=caveat)
        self.answers['month_rounding_disclosed'] = True
        self.reference.update(total_n=337)
        count = self.grade()['checks']['total_n']
        self.assertEqual(count['nearest_month_n'], 330)
        self.assertFalse(count['pass'])

    def test_calendar(self):
        self.sample.update(follow_up_convention='total_duration', adjusted_total_n=None)
        self.reference.update(total_n=None, adjusted_total_n=None, max_deaths=301.37)
        result = self.grade()
        self.assertFalse(result['design']['event_goal_feasible'])
        for name in ('total_n', 'sap_plan_complete'):
            self.assertEqual(result['checks'][name]['points'], 0)
        for name in ('adjusted_total_n', 'events_required', 'power_curve'):
            self.assertTrue(result['checks'][name]['pass'])

    def test_review_routing(self):
        deductions = {'json_gate': 'gate', 'json_hochberg': 'hochberg_critical_values'}
        components = {'sap_multiplicity': 'sap_plan_complete', 'script_computes': 'analysis_r_computes',
                      'power_curve_plot': 'power_curve_png', 'boundary_plot': 'boundary_plot_png'}
        baseline = self.grade()['reward']
        cases = [*review_cases(self.files), ({}, 'boundary_plot', False), ({}, 'power_curve_plot', False)]
        for changes, key, expected in cases:
            self.answers[key] = expected
            result = self.grade(changes)
            if key in deductions:
                self.assertEqual(deductions[key] not in result['deductions'], expected)
                loss = scorer.DEDUCTION
            else:
                self.assertEqual(result['checks'][components[key]]['pass'], expected)
                loss = scorer.WEIGHTS[components[key]]
            self.assertAlmostEqual(result['reward'], baseline if expected else baseline - loss)
            self.answers[key] = True
        self.answers['json_hochberg'] = False
        changed = self.files['multiple_testing.json'].replace(b'0.0125', b'0.0167')
        self.assertEqual(len(self.grade({'multiple_testing.json': changed})['deductions']), 1)
        del self.answers['json_gate']
        with self.assertRaises(RuntimeError):
            self.grade()


if __name__ == '__main__':
    unittest.main()
