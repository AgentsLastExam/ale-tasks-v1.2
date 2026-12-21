"""Offline scorer regressions. No solver or submitted code is executed."""

import unittest

import numpy as np
import pandas as pd

import score_outputs as scorer


def csv(table):
    return table.to_csv(index=False).encode('utf-8-sig')


class DiagnosticsTest(unittest.TestCase):
    def setUp(self):
        keys = pd.MultiIndex.from_product([range(1, 101), [1, 2]], names=scorer.KEYS).to_frame(index=False)
        self.train = keys.assign(treatment=keys.unit_id - 1, y_factual=keys.unit_id * 2)
        self.test = keys.assign(x7=keys.unit_id - 1, x14=keys.replication % 2)
        self.gold = keys.assign(mu0=0, mu1=keys.unit_id + .28)
        predictions = keys.assign(mu0_hat=0, mu1_hat=keys.unit_id, ite_hat=keys.unit_id)
        predictions = predictions.astype(float).iloc[::-1]
        self.selection = pd.DataFrame(dict(candidate_id=['01', '02'], method_name=['slope', 'intercept'],
                                           measured_method=['slope', 'intercept'], evaluation='held_out',
                                           objective='mse', selection_objective=[.25, 1.],
                                           selected=['Y', 'N'], valid_rows=2))
        self.evidence = pd.DataFrame(dict(candidate_id=['01', '01', '02', '02'], replication=1,
                                          unit_id=[1, 2, 1, 2], fold=['a', 'b'] * 2,
                                          used_for_fit=False, factual_hat=[2.5, 4.5, 3., 3.]))
        self.units = keys.assign(bin_id=keys.unit_id, propensity=keys.unit_id / 4)
        bins = [(rep, index, index / 4, int(index == 2), int(index == 1))
                for rep in range(1, 101) for index in range(5)]
        self.overlap = pd.DataFrame([*bins, ('pooled', 'all', .375, 100, 100)],
                                    columns=scorer.REQUIRED_OVERLAP_COLUMNS)
        self.subgroups = pd.DataFrame([('x7', 1, 100, 2, 0), ('x14', 0, 100, 1.5, .5)],
                                      columns=scorer.REQUIRED_SUBGROUP_COLUMNS)
        self.files = dict(output_csv=csv(predictions), model_selection=csv(self.selection),
                          validation=csv(self.evidence), overlap=csv(self.overlap), overlap_units=csv(self.units),
                          subgroup=csv(self.subgroups), run_notes=(
                              b'Model: slope versus constant. Compare factual errors on two training rows. '
                              b'Propensity uses fixed bins. Heterogeneity by two covariates.'))

    def score(self, **changes):
        return scorer.score_output_bundle(gold=self.gold, train=self.train, test=self.test, **(self.files | changes))

    def test_eligible(self):
        result = self.score()
        self.assertAlmostEqual(result.reward, .9, msg=result.reason)
        self.assertEqual(result.diagnostics['notes']['topics_not_detected'], [])
        self.assertEqual(result.diagnostics['overlap']['empty_bins'], 300)

    def test_proxy_and_fit_scope(self):
        selection = self.selection.assign(method_name=['averaged slopes', 'intercept'])
        for evaluation, flags, count in [('held_out', ['N', 'N'], 0), ('mixed', ['Y', 'N'], 1),
                                         ('fitted', ['Y', 'Y'], 2)]:
            with self.subTest(evaluation=evaluation):
                measurements = csv(self.evidence.assign(used_for_fit=flags + ['N', 'N']))
                selection.loc[0, 'evaluation'] = evaluation
                selection.loc[0, 'comparison_limit'] = (
                    f'Single slope; {count} rows used for fitting. Not held-out error of averaged slopes.')
                result = self.score(model_selection=csv(selection), validation=measurements)
                self.assertAlmostEqual(result.reward, .9, msg=result.reason)
                scope = result.diagnostics['selection']['declared_scope']['01']
                self.assertEqual((scope['evaluation'], scope['used_for_fit'], scope['proxy']),
                                 (evaluation, count, True))
                bad = selection.assign(comparison_limit=' ')
                result = self.score(model_selection=csv(bad), validation=measurements)
                self.assertEqual(result.reward, 0)
                self.assertIn('comparison_limit', result.reason)

    def test_fit_scope_cannot_be_relabelled(self):
        measurements = self.evidence.assign(used_for_fit=True)
        summary = self.selection.assign(evaluation='fitted', comparison_limit='Not out-of-sample error.')
        self.assertAlmostEqual(self.score(model_selection=csv(summary), validation=csv(measurements)).reward, .9)
        for table, rows, message in [
            (summary.assign(evaluation='held_out'), measurements, 'disagrees'),
            (summary, self.evidence, 'disagrees'),
            (summary.drop(columns='comparison_limit'), measurements, 'comparison_limit'),
            (summary.assign(measured_method=''), measurements, 'measured_method'),
            (summary, measurements.assign(used_for_fit='?'), 'used_for_fit'),
            (summary.assign(selection_objective=0), measurements, 'factual errors'),
        ]:
            with self.subTest(message=message):
                result = self.score(model_selection=csv(table), validation=csv(rows))
                self.assertEqual(result.reward, 0)
                self.assertAlmostEqual(result.prediction_reward, .9)
                self.assertIn(message, result.reason)

    def test_single_failures_keep_prediction_diagnostic(self):
        shifted = self.overlap.copy()
        shifted.loc[[1, 2], 'n_treated'] = [1, 0]
        for component, change in [
            ('selection', dict(validation=None)),
            ('selection', dict(model_selection=csv(self.selection.assign(selection_objective=[1., 2.])))),
            ('selection', dict(validation=csv(self.evidence.assign(replication=[1, 1, 1, 2])))),
            ('selection', dict(model_selection=csv(self.selection.assign(valid_rows=3)))),
            ('selection', dict(model_selection=csv(self.selection.assign(selected=True)))),
            ('overlap', dict(overlap=csv(shifted))),
            ('overlap', dict(overlap_units=csv(self.units.iloc[:-1]))),
            ('overlap', dict(overlap_units=csv(self.units.assign(propensity=.1)))),
            ('subgroups', dict(subgroup=csv(self.subgroups.assign(std_ite_hat=0)))),
            ('subgroups', dict(subgroup=csv(self.subgroups.assign(n=99)))),
            ('notes', dict(run_notes=b'too short')),
        ]:
            with self.subTest(component=component, field=next(iter(change))):
                result = self.score(**change)
                self.assertEqual(result.reward, 0)
                self.assertAlmostEqual(result.prediction_reward, .9)
                self.assertEqual(len(result.invalidators), 1)
                self.assertTrue(result.invalidators[0].startswith(component))

    def test_same_keys_and_counts_but_different_test(self):
        self.test.x7 = 1 - self.test.x7
        result = self.score()
        self.assertEqual(result.reward, 0)
        self.assertIn('means differ', result.reason)

    def test_weighted_fold_alternatives(self):
        evidence = self.evidence.assign(factual_hat=[2, 6, 3, 3], weight=[3, 1, 3, 1])
        for objective, value in [('mean_fold_rmse', 1), ('mse', 1), ('mae', .5), ('mean_fold_mse', 2)]:
            summary = self.selection.assign(objective=objective, selection_objective=[value, 1],
                                            selection_reason='prefer slope for extrapolation')
            result = self.score(validation=csv(evidence), model_selection=csv(summary))
            self.assertAlmostEqual(result.reward, .9, msg=result.reason)
        summary = summary.drop(columns='selection_reason')
        self.assertEqual(self.score(validation=csv(evidence), model_selection=csv(summary)).reward, 0)

    def test_overlapping_custom_members_and_sample_spread(self):
        members = pd.DataFrame([('either', 'all', 1, 1), ('either', 'all', 1, 2), ('one', 'first', 1, 1)],
                               columns=scorer.GROUP + scorer.KEYS)
        summary = pd.DataFrame([('either', 'all', 2, 1.5, np.sqrt(.5)), ('one', 'first', 1, 1, 0)],
                               columns=scorer.REQUIRED_SUBGROUP_COLUMNS)
        result = self.score(subgroup=csv(summary), subgroup_members=csv(members))
        self.assertAlmostEqual(result.reward, .9, msg=result.reason)
        for bad in [None, csv(members.iloc[[0, 0, 2]]), csv(members.assign(unit_id=3))]:
            self.assertEqual(self.score(subgroup=csv(summary), subgroup_members=bad).reward, 0)

    def test_effect_objective(self):
        evidence = self.evidence.drop(columns='factual_hat').assign(
            effect_hat=[1, 1, 0, 0], outcome_mean=3, propensity=.5)
        selection = csv(self.selection.assign(objective='r_loss'))
        self.assertAlmostEqual(self.score(model_selection=selection, validation=csv(evidence)).reward, .9)
        evidence.loc[0, 'propensity'] = .4
        self.assertEqual(self.score(model_selection=selection, validation=csv(evidence)).reward, 0)

    def test_tolerance_and_score_precision(self):
        for error, allowed in [(1.09e-5, True), (1.11e-5, False)]:
            row = pd.DataFrame([[1, 1, 0, 1, 1 + error]], columns=scorer.REQUIRED_OUTPUT_COLUMNS)
            self.assertEqual(scorer._parse_predictions(csv(row))[0] is not None, allowed)
        rewards = []
        for error in [.02095995, .041806907, 2.80]:
            self.gold.mu1 = self.gold.unit_id + error
            result = self.score()
            self.assertEqual(result.metric, error)
            rewards.append(result.prediction_reward)
        self.assertGreater(rewards[0], rewards[1])
        self.assertEqual([round(value, 2) for value in rewards], [.99, .99, 0])
        self.assertEqual(self.score(output_csv=None).reward, 0)


if __name__ == '__main__':
    unittest.main()
