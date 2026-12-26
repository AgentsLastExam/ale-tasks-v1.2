import csv
import io
import unittest

import score_outputs as scorer


STANDARD = {
    'hpylori_variable': 'LBXHP1',
    'hpylori_transform': 'log1p(LBXHP1)',
    'nsaid_rule': 'Per ID: any RXDDRUG containing a term from step 12 of the brief (case-insensitive)',
    'survey_weights_note': 'Survey weights, PSU and strata: none',
}


def encode(columns, rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=columns)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.subset = [dict.fromkeys(scorer.SUBSET_COLUMNS, '1') | {'id': str(index)}
                       for index in range(20)]
        self.summary = [dict(analysis=label, formula=scorer.SUMMARY_FORMULAS[label],
                             n=20, events=20, estimate=1, ci_low=0.8, ci_high=1.25, p_value=1,
                             or_change_pct_vs_modelA_subset='' if index < 2 else 0,
                             sddsrvyr_values=1, **STANDARD)
                        for index, label in enumerate(scorer.SUMMARY_ANALYSES)]
        self.reference_subset = encode(scorer.SUBSET_COLUMNS, self.subset)
        self.reference_summary = encode(scorer.SUMMARY_COLUMNS, self.summary)

    def score(self):
        return scorer.score_output_bundle(
            candidate_subset_csv=encode(scorer.SUBSET_COLUMNS, self.subset),
            candidate_summary_csv=encode(scorer.SUMMARY_COLUMNS, self.summary),
            reference_subset_csv=self.reference_subset, reference_summary_csv=self.reference_summary,
        )

    def test_equivalent_metadata(self):
        self.summary[1].update(
            hpylori_transform='natural logarithm of one plus LBXHP1',
            nsaid_rule='RXDDRUG keyword match: ' + ';'.join(reversed(scorer.NSAID_KEYWORDS)),
            survey_weights_note='Sampling weights (WTMEC2YR) and design variables (SDMVPSU, SDMVSTRA) were not used.',
        )
        self.summary[2].update(
            hpylori_transform='ln(LBXHP1 + 1.0)',
            nsaid_rule='Case-insensitive substring match against the NSAID keyword list (ibuprofen, naproxen, etc.)',
            survey_weights_note='Unweighted; no PSU or strata',
        )
        result = self.score()
        self.assertEqual(result.details['metadata']['matches'], 12)
        self.assertEqual(result.details['summary_stats']['computed_matches'], 13)
        self.assertTrue(result.passed)
        self.assertEqual(result.score, 1)

    def test_different_methods_with_correct_numbers(self):
        for row in self.summary:
            row.update(nsaid_rule='Exact match to a listed drug name only',
                       survey_weights_note='Unweighted, PSU-clustered standard errors')
        result = self.score()
        self.assertEqual(result.details['metadata']['matches'], 6)
        self.assertEqual(result.details['summary_stats']['computed_fraction'], 1)
        self.assertEqual(result.score, 0.95)
        self.assertFalse(result.passed)

    def test_incomplete_or_contradictory_notes(self):
        for column, notes in {
            'hpylori_variable': ['not LBXHP1 (used LBXCRP)'],
            'hpylori_transform': ['log1p not applied', 'log10(1 + LBXHP1)', 'log(1 + age)'],
            'nsaid_rule': ['listed keywords', 'Case-sensitive substring match to step 12',
                           STANDARD['nsaid_rule'] + '; exact match only',
                           'case-insensitive substrings from the list: ibuprofen and naproxen only'],
            'survey_weights_note': ['Unweighted', 'No survey weights or strata',
                                    'Unweighted, PSU and strata were used',
                                    'No weights or strata; PSU-clustered standard errors',
                                    'Unweighted; no PSU or strata; PSU-clustered standard errors',
                                    'survey-weighted (not unweighted)'],
        }.items():
            for note in notes:
                with self.subTest(note=note):
                    self.summary[0].update(STANDARD)
                    self.summary[0][column] = note
                    self.assertEqual(self.score().details['metadata']['matches'], 11)

    def test_missing_fits_are_not_prescribed_matches(self):
        for row in self.summary:
            for column in ('estimate', 'ci_low', 'ci_high', 'p_value', 'or_change_pct_vs_modelA_subset'):
                row[column] = ''
        result = self.score()
        stats = result.details['summary_stats']
        self.assertEqual((stats['computed_matches'], stats['computed_total']), (0, 13))
        self.assertEqual(stats['computed_subtotal'], 0)
        self.assertAlmostEqual(stats['computed_maximum'], 0.25 * 13 / 18)
        self.assertEqual((stats['prescribed_matches'], stats['prescribed_total']), (5, 5))
        self.assertEqual(result.score, 0.819444)
        self.assertFalse(result.passed)
        self.assertIn('0/13', result.reason)

    def test_each_computed_result_matters_after_rounding(self):
        for row in self.summary:
            for column in scorer.SUMMARY_STAT_COLUMNS:
                if column == 'sddsrvyr_values' or row[column] == '':
                    continue
                with self.subTest(analysis=row['analysis'], column=column):
                    original = row[column]
                    row[column] = ''
                    result = self.score()
                    row[column] = original
                    stats = result.details['summary_stats']
                    self.assertEqual(stats['computed_matches'], 12)
                    self.assertAlmostEqual(stats['computed_subtotal'], 0.25 * 12 / 18)
                    self.assertEqual(result.score, 0.986111)
                    self.assertFalse(result.passed)

    def test_rounded_full_reward_is_not_an_exact_match(self):
        self.subset[0]['MM_count'] = 0
        result = self.score()
        self.assertGreater(result.score, 0.995)
        self.assertLess(result.score, 1)
        self.assertFalse(result.passed)
        self.assertEqual(result.details['summary_stats']['computed_matches'], 13)
        self.assertAlmostEqual(result.details['summary_stats']['computed_subtotal'], 0.25 * 13 / 18)
        self.assertIn('partial_match', result.reason)
