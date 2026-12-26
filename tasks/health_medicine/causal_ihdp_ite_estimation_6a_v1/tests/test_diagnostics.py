"""Offline scorer regressions. No solver or submitted code is executed."""

import json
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

    def pooled_score(self, pooled, required=None):
        if required is None:
            required = self.overlap[self.overlap.replication.ne('pooled')]
        return self.score(overlap=csv(pd.concat([required, pooled], ignore_index=True)))

    def test_optional_pooled_representations(self):
        pooled = self.overlap[self.overlap.replication.eq('pooled')]
        bins = pd.DataFrame([('pooled', 1, .25, 0, 100), ('pooled', 2, .5, 100, 0),
                             ('pooled', 0, .8, 0, 0)], columns=scorer.REQUIRED_OVERLAP_COLUMNS)
        variants = [pooled, pooled.assign(bin_id='grand total'), pooled.assign(bin_id=1), bins, bins.iloc[:1],
                    pd.concat([bins, pooled]), bins.assign(replication=' POOLED ').iloc[::-1]]
        for summary in variants:
            with self.subTest(rows=len(summary)):
                result = self.pooled_score(summary)
                self.assertAlmostEqual(result.reward, .9, msg=result.reason)
                self.assertEqual(result.artifact_warnings, [])
                self.assertEqual(result.diagnostics['overlap']['pooled']['score'], 1)
        result = self.pooled_score(pooled.iloc[:0])
        self.assertAlmostEqual(result.reward, .9)
        self.assertIsNone(result.diagnostics['overlap']['pooled']['score'])

    def test_optional_pooled_errors_are_local_and_field_specific(self):
        pooled = self.overlap[self.overlap.replication.eq('pooled')]
        for field, value in [('n_treated', 101), ('n_control', 100.1), ('propensity_mean', .376),
                             ('propensity_mean', 'invalid'), ('n_treated', ''),
                             ('propensity_mean', np.inf), ('propensity_mean', -1)]:
            with self.subTest(field=field, value=value):
                result = self.pooled_score(pooled.assign(**{field: value}))
                self.assertAlmostEqual(result.reward, .9)
                self.assertEqual(result.invalidators, [])
                self.assertEqual(len(result.artifact_warnings), 1)
                detail = result.diagnostics['overlap']['pooled']
                json.dumps(result.diagnostics, allow_nan=False)
                self.assertAlmostEqual(detail['score'], 2 / 3)
                self.assertEqual(detail['details'][0]['checks'],
                                 {name: name != field for name in ['n_treated', 'n_control', 'propensity_mean']})
        for offset, accepted in [(4.7e-6, True), (4.8e-6, False)]:
            result = self.pooled_score(pooled.assign(propensity_mean=.375 + offset))
            self.assertEqual(bool(result.artifact_warnings), not accepted)

    def test_pooled_extra_rows_do_not_change_valid_rows(self):
        good = pd.DataFrame([('pooled', 1, .25, 0, 100)], columns=scorer.REQUIRED_OVERLAP_COLUMNS)
        invalid = pd.DataFrame([('pooled', 'unknown', '', 'bad', 0)], columns=good.columns)
        duplicate = pd.DataFrame([('pooled', 2, .5, 100, 0)] * 2, columns=good.columns)
        duplicate_total = pd.DataFrame([('pooled', 'all', .375, 100, 100),
                                       ('pooled', 'ALL', .375, 100, 100)], columns=good.columns)
        for extras in [invalid, duplicate, duplicate_total]:
            result = self.pooled_score(pd.concat([good, extras]))
            detail = result.diagnostics['overlap']['pooled']
            self.assertAlmostEqual(result.reward, .9)
            self.assertEqual(detail['correct_checks'], 3)
            self.assertEqual(detail['details'][0]['score'], 1)
            self.assertEqual(detail['details'][1]['score'], 0)

    def test_pooled_means_are_unit_weighted(self):
        keys = pd.DataFrame([(replication, unit) for replication in range(1, 101)
                             for unit in range(1, 3 if replication % 2 else 5)], columns=scorer.KEYS)
        train = keys.assign(treatment=keys.unit_id % 2)
        units = keys.assign(bin_id='shared', propensity=np.where(keys.replication % 2, .2, .8))
        joined = units.merge(train, on=scorer.KEYS)
        summary = joined.groupby(['replication', 'bin_id']).agg(
            propensity_mean=('propensity', 'mean'), n_treated=('treatment', 'sum'), total=('treatment', 'size'))
        summary['n_control'] = summary.total - summary.n_treated
        summary = summary.reset_index().drop(columns='total')
        empty = pd.DataFrame([(replication, f'empty-{index}', 0, 0, 0) for replication in range(1, 101)
                              for index in range(4)], columns=scorer.REQUIRED_OVERLAP_COLUMNS)
        required = pd.concat([summary, empty])
        for mean, expected in [(.6, 1), (.5, 2 / 3)]:
            pooled = pd.DataFrame([('pooled', 'shared', mean, 150, 150)], columns=scorer.REQUIRED_OVERLAP_COLUMNS)
            result = scorer._overlap(csv(pd.concat([required, pooled])), csv(units), train)
            self.assertAlmostEqual(result['pooled']['score'], expected)

    def test_optional_rows_never_replace_required_evidence(self):
        pooled = self.overlap[self.overlap.replication.eq('pooled')].assign(propensity_mean='bad')
        required = self.overlap[self.overlap.replication.ne('pooled')]
        for table in [required[required.replication.ne(100)], required.assign(propensity_mean=.8),
                      required.assign(n_control=0), required.assign(bin_id='same'), required.iloc[:0]]:
            result = self.pooled_score(pooled, table)
            self.assertAlmostEqual(result.reward, .81)
            self.assertAlmostEqual(result.prediction_reward, .9)
            self.assertTrue(result.invalidators[0].startswith('overlap:'))
        invalid = self.files['output_csv'].decode('utf-8-sig').replace('1.0,1.0,0.0,1.0,1.0',
                                                                     '1.0,1.0,0.0,1.0,2.0').encode()
        result = self.score(output_csv=invalid)
        self.assertEqual(result.reward, 0)
        self.assertIsNone(result.metric)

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
                self.assertAlmostEqual(result.reward, .765)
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
                self.assertAlmostEqual(result.reward, .765)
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
                self.assertAlmostEqual(result.reward, .9 * (1 - {'selection': .15, 'overlap': .10, 'subgroups': .10, 'notes': .05}[component]))
                self.assertAlmostEqual(result.prediction_reward, .9)
                self.assertEqual(len(result.invalidators), 1)
                self.assertTrue(result.invalidators[0].startswith(component))

    def test_same_keys_and_counts_but_different_test(self):
        self.test.x7 = 1 - self.test.x7
        result = self.score()
        self.assertAlmostEqual(result.reward, .81)
        self.assertIn('means differ', result.reason)

    def test_weighted_fold_alternatives(self):
        evidence = self.evidence.assign(factual_hat=[2, 6, 3, 3], weight=[3, 1, 3, 1])
        for objective, value in [('mean_fold_rmse', 1), ('mse', 1), ('mae', .5), ('mean_fold_mse', 2)]:
            summary = self.selection.assign(objective=objective, selection_objective=[value, 1],
                                            selection_reason='prefer slope for extrapolation')
            result = self.score(validation=csv(evidence), model_selection=csv(summary))
            self.assertAlmostEqual(result.reward, .9, msg=result.reason)
        summary = summary.drop(columns='selection_reason')
        self.assertAlmostEqual(self.score(validation=csv(evidence), model_selection=csv(summary)).reward, .765)

    def test_overlapping_custom_members_and_sample_spread(self):
        members = pd.DataFrame([('either', 'all', 1, 1), ('either', 'all', 1, 2), ('one', 'first', 1, 1)],
                               columns=scorer.GROUP + scorer.KEYS)
        summary = pd.DataFrame([('either', 'all', 2, 1.5, np.sqrt(.5)), ('one', 'first', 1, 1, 0)],
                               columns=scorer.REQUIRED_SUBGROUP_COLUMNS)
        result = self.score(subgroup=csv(summary), subgroup_members=csv(members))
        self.assertAlmostEqual(result.reward, .9, msg=result.reason)
        for bad in [None, csv(members.iloc[[0, 0, 2]]), csv(members.assign(unit_id=3))]:
            self.assertAlmostEqual(self.score(subgroup=csv(summary), subgroup_members=bad).reward, .81)

    def test_effect_objective(self):
        evidence = self.evidence.drop(columns='factual_hat').assign(
            effect_hat=[1, 1, 0, 0], outcome_mean=3, propensity=.5)
        selection = csv(self.selection.assign(objective='r_loss'))
        self.assertAlmostEqual(self.score(model_selection=selection, validation=csv(evidence)).reward, .9)
        evidence.loc[0, 'propensity'] = .4
        self.assertAlmostEqual(self.score(model_selection=selection, validation=csv(evidence)).reward, .765)

    def test_independent_losses_accumulate_once(self):
        partial = self.score(validation=None, overlap=None, run_notes=None)
        self.assertAlmostEqual(partial.reward, .9 * .70)
        self.assertEqual(len(partial.invalidators), 3)
        absent = self.score(validation=None, overlap=None, subgroup=None, run_notes=None)
        self.assertAlmostEqual(absent.reward, .9 * .60)
        self.assertEqual(len(absent.invalidators), 4)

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
