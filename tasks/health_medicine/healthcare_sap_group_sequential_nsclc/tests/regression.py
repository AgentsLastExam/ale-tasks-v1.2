"""Offline grading checks. Judge decisions here are test doubles, not model verdicts.

review_cases accepts a complete matching reference bundle (non-default design,
with documented invocation) for paired semantic checks with a real reviewer.
"""

import json
import math
from statistics import NormalDist
import unittest
from unittest.mock import patch

import sap_score as scorer
import script_review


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


def computed_script_answer(evidence='Test double: computed data flow, not an executed submission.'):
    return {**{name: value for key in script_review.CHECKS
               for name, value in ((key, True), (key + '_reason', evidence))},
            'quantities': {key: {'status': 'computed', 'evidence': evidence} for key in script_review.DERIVED}}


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
        self.script_answer = computed_script_answer()
        self.reference.update(nominal_cp_threshold=.2, given_inputs={
            'interim_analyses': {'futility': {'rule': 'binding, stop if conditional_power < 0.20'}}})
        self.files['analysis.R'] = b'boundary_plot.png'

    def grade(self, changes=None):
        files = dict(self.files, **(changes or {}))
        files['sample_size.json'] = json.dumps(self.sample).encode()

        def design(request):
            return dict(self.reference, power_curve=[1.53 - hr for hr in request['hazard_ratios']])

        def judge(prompt, schema, attachments):
            self.assertIn(files['multiple_testing.json'].decode(), prompt)
            self.assertIn(files['sample_size.json'].decode(), prompt)
            self.assertEqual(attachments['SAP.md'], files['SAP.md'])
            if schema == script_review.SCHEMA:
                self.script_prompt = prompt
                self.assertEqual(attachments['analysis.R'], files['analysis.R'])
                self.assertEqual(set(attachments), {'SAP.md', 'analysis.R'})
                return self.script_answer
            self.prompt = prompt
            self.assertNotIn('analysis.R', attachments)
            return self.answers

        with patch.object(scorer, 'png_ok', return_value=(True, 'test double', b'image')):
            return scorer.score(files, design, judge)

    def test_missing_component_only_withholds_dependent_credit(self):
        whole = self.grade()
        for filename, component in (("boundary_plot.png", "boundary_plot_png"),
                                    ("analysis.R", "analysis_r_computes")):
            with self.subTest(file=filename):
                partial = self.grade({filename: b""})
                self.assertEqual(partial["missing_files"], [filename])
                self.assertEqual(partial["checks"][component]["points"], 0)
                self.assertAlmostEqual(partial["reward"], whole["reward"] - whole["checks"][component]["points"])
                self.assertGreater(partial["reward"], 0)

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
        components = {'sap_multiplicity': 'sap_plan_complete',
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

    def test_given_parameter_vs_derived_answer(self):
        """Actual numeric/aggregation checks; semantic classifications are explicit doubles.

        The source pairs are inert examples, never executed. They test the distinction
        encoded in the rubric/context and decision combination, not model reliability.
        """
        z = (2.0 - math.log(1/.73) * math.sqrt(326/4) * .5
             - NormalDist().inv_cdf(.8) * math.sqrt(.5)) / math.sqrt(.5)
        self.reference['futility_z'] = z
        self.sample.update(schoenfeld_events=317, inflation_factor=1.027)

        def boundaries(f):
            return ('look,info_fraction,events_at_look,efficacy_z_boundary,futility_z_boundary\n'
                    f'1,.5,163,3,{f}\n2,.75,244.5,2.4,NA\n3,1,326,2,NA\n').encode()

        self.files['boundaries.csv'] = boundaries(z)
        expression = '(b[k] - log(1/hr)*sqrt(D/4)*(1-t) - qnorm(1-cp)*sqrt(1-t))/sqrt(t)'
        results = []
        for input_expression in ('0.20', '2e-1', '20/100',
                                 'as.numeric(sub(".*< ", "", proto$interim_analyses$futility$rule))'):
            # This computation fragment stands for the affected part of an otherwise
            # matching generator. Missing unrelated exports are not asserted to exist.
            code = f'proto <- fromJSON("input/protocol.json")\ncp <- {input_expression}\nf <- {expression}\n'
            self.script_answer['quantities']['futility_z']['evidence'] = f'f <- {expression}; cp is a GIVEN probability.'
            result = self.grade({'analysis.R': code.encode()})
            results.append(result)
            self.assertAlmostEqual(result['reward'], 1.0)
            self.assertEqual(result['checks']['analysis_r_computes']['points'], .05)
            self.assertIn('given_cp_probability', self.script_prompt)
            self.assertIn('conditional_power < 0.20', self.script_prompt)
            self.assertIn('NOT the derived look-1 stopping Z', self.script_prompt)
            self.assertEqual(result['script_review']['context']['given_cp_probability'], .2)
            self.assertNotIn('analysis_r_computes', result['script_review']['context']['numerical_checks'])
            self.assertTrue(all('points' not in item for item in
                                result['script_review']['context']['numerical_checks'].values()))
        self.assertTrue(all(r['checks'] == results[0]['checks'] for r in results))

        # Correct numerical answer typed in instead of derived: numeric points survive,
        # but the actual hard-coded derived answer must still lose the five script points.
        self.script_answer['quantities']['futility_z'] = {'status': 'hard_coded', 'evidence': f'f <- {z}'}
        hardcoded = self.grade({'analysis.R': f'f <- {z}\n'.encode()})
        self.assertEqual(hardcoded['checks']['futility']['points'], .12)
        self.assertEqual(hardcoded['checks']['analysis_r_computes']['points'], 0)
        self.assertEqual(hardcoded['script_review']['failed_checks'], ['futility_z'])
        self.assertAlmostEqual(hardcoded['reward'], .95)

        # Changed meaning: use the probability AS the stopping Z. Passing the script
        # review cannot override the independent numerical failure.
        self.script_answer = computed_script_answer()
        wrong = self.grade({'boundaries.csv': boundaries(.2)})
        self.assertEqual(wrong['checks']['futility']['points'], 0)
        self.assertEqual(wrong['checks']['analysis_r_computes']['points'], .05)
        self.assertAlmostEqual(wrong['reward'], .88)
        for error, expected in ((.019, .12), (.021, 0)):
            result = self.grade({'boundaries.csv': boundaries(z + error)})
            self.assertEqual(result['checks']['futility']['points'], expected)
            self.assertAlmostEqual(result['reward'], .88 + expected)

        # A partial export/configuration failure is still worth zero script points;
        # independent mathematical credit is unaffected (A3 regression).
        for key in script_review.CHECKS:
            self.script_answer[key] = False
            result = self.grade()
            self.assertAlmostEqual(result['reward'], .95)
            self.assertEqual(result['checks']['futility']['points'], .12)
            self.script_answer[key] = True
        malformed = self.grade({'analysis.R': b'\xff'})
        self.assertAlmostEqual(malformed['reward'], .95)

    def test_script_review_schema_failure(self):
        for key in script_review.DERIVED:
            self.script_answer = computed_script_answer()
            self.script_answer['quantities'][key]['status'] = 'hard_coded'
            self.assertEqual(self.grade()['checks']['analysis_r_computes']['points'], 0)
            self.script_answer['quantities'][key]['status'] = 'missing'
            self.assertEqual(self.grade()['checks']['analysis_r_computes']['points'], 0)
            self.script_answer['quantities'][key]['status'] = 'unknown'
            with self.assertRaises(RuntimeError):
                self.grade()
        self.script_answer = computed_script_answer()
        del self.script_answer['quantities']['futility_z']
        with self.assertRaises(RuntimeError):
            self.grade()
        self.script_answer = computed_script_answer()
        self.script_answer['quantities']['futility_z']['evidence'] = ''
        with self.assertRaises(RuntimeError):
            self.grade()


if __name__ == '__main__':
    unittest.main()
