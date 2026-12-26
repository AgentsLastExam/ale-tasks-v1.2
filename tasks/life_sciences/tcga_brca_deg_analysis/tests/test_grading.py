import copy
import unittest
from pathlib import Path
from unittest.mock import patch

import plot_judge
import score_outputs as scorer


HEADER = ','.join(scorer.RESULT_COLUMNS) + '\n'
ROWS = [
    'A,3.1234,1.1234,2,40,1.234e-100,4.936e-100',
    'B,-2,0,-2,-4,0.004,0.008',
    'C,2,0,2,3,0.009,0.012',
    'D,0.5,0,0.5,1,0.3,0.3',
    'E,1,1,0,NA,,',
]


def table(rows):
    return scorer.parse_table((HEADER + '\n'.join(rows)).encode(), 'fixture')


class GradingTests(unittest.TestCase):
    def setUp(self):
        self.full = table(ROWS)
        self.sig = table(ROWS[:3])
        values = copy.deepcopy(self.full.values)
        self.ref = scorer.Reference(
            1234, 50, 8, set('ABCDE'), {'E'}, list('ABCD'),
            {key: values[key] for key in ('mean_tumor', 'mean_normal')},
            values['log2FC'], values['t_statistic'], values['pvalue'], set('ABC'),
            {'up': {'A'}, 'down': {'B'}})
        self.manifest = dict(dataset='The Cancer Genome Atlas Breast Invasive Carcinoma',
                             comparison='Primary Tumour vs Solid Tissue Normal', tumor_samples='1,234',
                             normal_samples=50, total_genes_tested=4, significant_degs=3, significant_up=2,
                             significant_down=1, tool_name='analysis', tool_version='1.0', truth_set_source='panel',
                             run_status='complete', fc_threshold=1, padj_threshold=.05,
                             benchmark_denominator='all_calls', benchmark_aggregation='pooled')

    def stats(self, full):
        report = scorer.ScoreReport()
        scorer.check_statistics(full, self.ref, report)
        return report.finish()

    def significant(self, sig):
        report = scorer.ScoreReport()
        scorer.check_significant(sig, self.full, self.ref, report)
        return report.finish()

    def test_families(self):
        self.assertTrue(self.stats(self.full).passed)
        neutral = table(ROWS[:-1] + ['E,1,1,0,0,1,1'])
        self.assertTrue(self.stats(neutral).passed)
        for gene in 'ABCD':
            neutral.padj[gene] *= 1.25
        self.assertTrue(self.stats(neutral).passed)
        self.assertFalse(self.stats(table(ROWS[:-1] + ['E,1,1,0,20,1e-25,1e-24'])).passed)
        self.full.padj['A'] *= 0.5
        self.assertFalse(self.stats(self.full).passed)

    def test_precision(self):
        rounded = ['A,3.12,1.12,2,40,1.23e-100,4.94e-100'] + ROWS[1:]
        self.assertTrue(self.stats(table(rounded)).passed)
        self.assertTrue(self.stats(table([rounded[0].replace('1.23e', '1.23000e')] + ROWS[1:])).passed)
        self.assertTrue(self.significant(table(rounded[:3])).passed)
        for prob, adjusted in [('0.000000', '0'), ('1e-100', '4e-100'), ('1.23e-100', '0')]:
            bad = table([f'A,3.12,1.12,2,40,{prob},{adjusted}'] + ROWS[1:])
            self.assertFalse(self.stats(bad).passed)
        self.assertTrue(scorer.agrees(0, 0, 0))
        self.assertFalse(scorer.agrees(0, 1e-310, 0))

    def test_alignment_and_sign(self):
        self.assertTrue(self.significant(table(ROWS[2::-1])).passed)
        for column in scorer.RESULT_COLUMNS[1:]:
            broken = copy.deepcopy(self.sig)
            broken.values[column]['A'] = None
            self.assertFalse(self.significant(broken).passed)
        shifted = table(['B' + ROWS[0][1:], 'A' + ROWS[1][1:], ROWS[2]])
        self.assertFalse(self.significant(shifted).passed)
        for gene in 'ABCD':
            self.full.values['t_statistic'][gene] *= -1
        self.assertTrue(self.stats(self.full).passed)
        self.assertFalse(self.significant(self.sig).passed)
        self.full.values['t_statistic']['B'] *= -1
        self.assertFalse(self.stats(self.full).passed)

    def test_means_and_universe(self):
        self.assertFalse(self.stats(table(ROWS + ['X,0,0,0,,,'])).passed)
        self.assertFalse(self.stats(table(ROWS[1:])).passed)
        with self.assertRaises(ValueError):
            table(ROWS + [ROWS[0].lower()])
        swapped = table([ROWS[0].replace('3.1234,1.1234', '1.1234,3.1234')] + ROWS[1:])
        self.assertLess(self.stats(swapped).metrics['effect_consistency'], 1)
        shifted = table([ROWS[0].replace('3.1234,1.1234', '4.1234,2.1234')] + ROWS[1:])
        self.assertFalse(self.stats(shifted).passed)

    def test_constant_omissions(self):
        omitted = table(ROWS[:-1])
        stats = self.stats(omitted)
        self.assertTrue(stats.passed, stats.failures)
        self.assertEqual(stats.metrics['omitted_constants'], 1)
        self.assertEqual(stats.metrics['filtered_genes_accounted'], 1)
        self.assertEqual(stats.metrics['filtered_genes_present'], .8)
        self.assertFalse(self.stats(table(ROWS[:3] + ROWS[4:])).passed)
        for gene in omitted.fc:
            omitted.padj[gene] *= 1.25
        self.assertFalse(self.stats(omitted).passed)

    def test_omission_reports(self):
        omitted = table(ROWS[:-1])
        summary = 'Matched tumor samples: 1234\nNormal samples: 50\nRaw genes: 8\nGenes retained: 5'

        def check(full, text, tested):
            report = scorer.ScoreReport()
            manifest = self.manifest | {'total_genes_tested': tested}
            scorer.check_manifest(manifest, full, self.sig, self.ref, report)
            scorer.check_summary(text, self.ref, self.sig, report, full, manifest)
            return report.finish().passed

        self.assertTrue(check(omitted, summary, 4))
        self.assertTrue(check(omitted, summary + '\nConstant genes omitted: 1\nGenes tested: 4', 4))
        self.assertTrue(check(omitted, summary + '\nConstant genes after filtering: 1', 4))
        annotated = summary.replace('Genes retained', 'Genes after filtering (before removing constants)')
        self.assertTrue(check(omitted, annotated + '\nNonconstant genes after filtering: 4', 4))
        self.assertTrue(check(self.full, summary + '\nGenes tested (nonconstant only): 4', 5))
        self.assertTrue(check(self.full, summary + '\nGenes without a defined test (constant): 1', 4))
        self.assertTrue(check(self.full, summary + '\nDefined tests: 4\nGenes tested: 5', 5))
        self.assertTrue(check(self.full, summary + '\nGenes tested: 4\nGenes removed by filter: 3', 4))
        self.assertFalse(check(omitted, summary[:-1] + '4', 4))
        self.assertFalse(check(omitted, summary, 5))
        for stale in ('Constant genes omitted: 0', 'Constant genes after filtering: 5',
                      'Genes without a defined test: 0', 'Genes tested: 5', 'Defined tests: 5',
                      'Nonconstant genes after filtering: 5',
                      'Genes removed by filter: 4', 'Tumor samples: 50'):
            with self.subTest(stale=stale):
                self.assertFalse(check(omitted, summary + '\n' + stale, 4))

    def test_reports(self):
        summary = 'Tumour samples: 1,234\nNormal samples: 50\nRaw genes: 8\nGenes retained: 5\nUp-regulated in tumor: 2'
        for text, valid in ((summary, True), (summary.replace('Raw genes: 8', ''), False),
                            (summary.replace('Tumour samples', 'Tumour samples matched to clinical data'), True),
                            (summary.replace('1,234', '50').replace('Normal samples: 50', 'Normal samples: 1234'), False),
                            (summary + '\nGenes retained: 8', False), (summary[:-1] + '1', False)):
            report = scorer.ScoreReport()
            scorer.check_summary(text, self.ref, self.sig, report)
            self.assertEqual(report.finish().passed, valid)
        for edit in ({}, {'dataset': 'TCGA-LUAD'}, {'significant_degs': 4}, {'significant_down': 2},
                     {'total_genes_tested': 8}, {'padj_threshold': .1}, {'fc_threshold': 2},
                     {'tool_version': ''}, {'truth_set_source': None}, {'run_status': ''}):
            report = scorer.ScoreReport()
            scorer.check_manifest(self.manifest | edit, self.full, self.sig, self.ref, report)
            self.assertEqual(report.finish().passed, not edit)

    def test_benchmark(self):
        def check(csv_rows, denominator='all_calls', aggregation='pooled'):
            report = scorer.ScoreReport()
            values = scorer.parse_benchmark(('metric,up,down,overall\nrecall,1,1,1\n' + csv_rows).encode())
            scorer.check_benchmark(values, self.sig, self.ref,
                                   dict(benchmark_denominator=denominator, benchmark_aggregation=aggregation), report)
            return report.finish().passed

        pooled = 'precision,.5,1,.667\nf1,.667,1,.8'
        self.assertTrue(check(pooled))
        self.assertTrue(check('precision,1,1,1\nf1,1,1,1', 'panel_found'))
        self.assertTrue(check('precision,1,1,1\nf1,1,1,1', 'panel_calls'))
        self.assertTrue(check('precision,.5,1,.75\nf1,.667,1,.833', aggregation='macro'))
        self.assertTrue(check('precision,.5,1,.75\nf1,.667,1,.857', aggregation='macro_pr'))
        self.assertFalse(check('precision,.5,1,1\nf1,.667,1,1'))
        self.assertFalse(check(pooled, aggregation='macro'))
        self.assertFalse(check(pooled, None))
        self.assertFalse(check(pooled, aggregation=None))
        for denominator in ('all_calls', 'panel_calls', 'panel_found'):
            self.assertFalse(check('precision,1,1,.667\nf1,1,1,.8', denominator))

    def test_chart_votes(self):
        payloads = {name + '.png': b'' for name in plot_judge.PLOTS}
        for votes in ([True, True, False], [False, True, False]):
            responses = iter(votes)

            def judge(prompt, schema, files):
                self.assertIn('Reject an axis explicitly labeled raw', prompt)
                self.assertIn('reversed log scale', prompt)
                self.assertEqual(len(files), 2)
                return {'pca_plot': {'clearly_not_requested': False},
                        'volcano_plot': {'clearly_not_requested': next(responses)}}

            with patch.object(plot_judge, 'reencode', return_value=None):
                passed, record = plot_judge.check(payloads, Path('.'), judge)
            self.assertTrue(passed['pca_plot'])
            self.assertEqual(passed['volcano_plot'], sum(votes) < 2)
            self.assertEqual(record['volcano_plot']['votes_against'], sum(votes))


if __name__ == '__main__':
    unittest.main()
