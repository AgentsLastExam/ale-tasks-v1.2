"""Paired semantic controls for declarations and displayed result claims."""

import math
import unittest
import xml.etree.ElementTree as ET

import score_svg as scorer
import tracks
from test_grading import REFERENCE, VALUES, view


class Interpretation(unittest.TestCase):
    def test_equivalent_transforms(self):
        cases = [('sqrt', 'square-root', math.sqrt), ('power:0.5', 'sqrt', math.sqrt),
                 ('power:5e-1', 'square root', math.sqrt), ('power:1.0', 'linear', float),
                 ('log1p:1', 'log(1 + value)', math.log1p), ('asinh:1', 'asinh', math.asinh)]
        for declaration, label, transform in cases:
            with self.subTest(declaration=declaration):
                choices = scorer.scales(ET.Element('svg', {'data-scale': declaration}), label)
                self.assertEqual(len(choices), 1)
                function = next(iter(choices.values()))
                for value in (0, .01, .5, 2, 100):
                    self.assertAlmostEqual(function(value), transform(value))

    def test_conflicting_and_malformed_transforms(self):
        for declaration, label in [('power:0.51', 'sqrt'), ('power:2', 'linear'),
                                   ('power:1', 'square-root'), ('sqrt', 'log1p'),
                                   ('power:NaN', ''), ('sqrt:2', ''), ('linear:0', ''),
                                   ('power:', ''), ('power:-0.5', '')]:
            with self.subTest(declaration=declaration, label=label):
                self.assertFalse(scorer.scales(ET.Element('svg', {'data-scale': declaration}), label))

    def test_scoped_assertions(self):
        for scope in ('File-wide', 'Genome-wide', 'Whole file', 'File wide', 'File\u2011wide', 'Global'):
            for caption in (f'{scope}: 3,081 SV records; none overlap this window.',
                            f'VCF: no calls here; 3,081 records {scope.lower()}.',
                            f'{scope} VCF (3,081 records); no calls here.',
                            f'{scope}: 3,081 SV records (90 on chr17) — none intersect this window.'):
                with self.subTest(caption=caption):
                    self.assertFalse(tracks.contradiction(caption, scorer.START, scorer.END))
            for caption in (f'{scope}: 3,081 SV records; 2 calls in this window.',
                            f'VCF: 2 calls here; 3,081 records {scope.lower()}.',
                            f'{scope} VCF (3,081 records); here: 2 calls.',
                            f'{scope} VCF (2 calls in this window).',
                            f'{scope}: 3,081 SV records — 2 intersect this window.'):
                with self.subTest(caption=caption):
                    self.assertTrue(tracks.contradiction(caption, scorer.START, scorer.END))
        self.assertFalse(tracks.empty_result('File-wide: 0 records'))
        self.assertFalse(tracks.empty_result('VCF: 3,081 records file-wide'))
        self.assertFalse(tracks.contradiction('Global: 3,081 records; local: no calls', scorer.START, scorer.END))
        self.assertTrue(tracks.contradiction('Global: 3,081 records; local: 2 calls', scorer.START, scorer.END))
        for caption in ('VCF: 0 overlaps out of 3,081 records file-wide',
                        '0 of 3,081 file-wide SV records overlap this window'):
            self.assertTrue(tracks.empty_result(caption), caption)
            self.assertFalse(tracks.contradiction(caption, scorer.START, scorer.END), caption)
            self.assertTrue(tracks.contradiction(caption.replace('0 ', '2 ', 1), scorer.START, scorer.END), caption)
        self.assertTrue(tracks.contradiction('VCF: a total of 2 calls in this window', scorer.START, scorer.END))
        for note in ('Rule: show up to 2 calls', 'VCF: at most 2 records',
                     'Subset: 90 records pass the quality filter'):
            self.assertFalse(tracks.contradiction(note, scorer.START, scorer.END), note)

    def test_context_annotations(self):
        for note in ('Nearest chr17 breakpoints: 7,337,647 (DEL, left) and 8,808,527 (BND, right)',
                     '7 records in the 2.1 Mb context window (3 DEL, 4 BND)',
                     'The nearest call is 235,191 bp away.'):
            self.assertFalse(tracks.contradiction(note, scorer.START, scorer.END), note)
        for note in ('Nearest chr17 breakpoints: 7,581,500', 'VCF: breakpoints: 2',
                     '7 records in the context window (3 DEL in this window)'):
            self.assertTrue(tracks.contradiction(note, scorer.START, scorer.END), note)

    def test_rules_are_not_results(self):
        rules = ['An SV record is shown if its span or a breakend mate intersects the window.',
                 'If 2 calls overlap, display both calls.',
                 'A deletion would be drawn in this window if present.',
                 'A breakend is displayed when its mate intersects this window.',
                 'If no calls overlap, label the track empty.']
        for rule in rules:
            with self.subTest(rule=rule):
                self.assertFalse(tracks.contradiction(rule, scorer.START, scorer.END))
                self.assertFalse(tracks.empty_result(rule))
                self.assertTrue(tracks.contradiction(rule + '; here: 2 calls', scorer.START, scorer.END))
                self.assertTrue(tracks.empty_result(rule + '; VCF: no calls here'))
        for assertion in ('A deletion overlaps this window.', 'There is a deletion in this window.',
                          'There are two calls.', 'A variant is present in this window.',
                          '2 SVs overlap this window.', 'Variant at chr17:7581000'):
            self.assertTrue(tracks.contradiction(assertion, scorer.START, scorer.END), assertion)

    def test_component_and_total_invariance(self):
        square_root = view(scale='square-root', values=[10*math.sqrt(value) for value in VALUES])
        original = scorer.score_svg_bytes(square_root.encode(), REFERENCE)
        self.assertEqual(original.score, 1)
        for declaration in ('sqrt', 'power:0.5', 'power:5e-1'):
            document = square_root.replace('<svg ', f'<svg data-scale="{declaration}" ', 1)
            result = scorer.score_svg_bytes(document.encode(), REFERENCE)
            self.assertEqual(result.checks, original.checks)
            self.assertEqual(result.score, original.score)
        wrong = square_root.replace('<svg ', '<svg data-scale="power:0.51" ', 1)
        result = scorer.score_svg_bytes(wrong.encode(), REFERENCE)
        self.assertFalse(result.checks['graphical_evidence'])
        self.assertTrue(result.checks['track_evidence'])
        self.assertEqual(result.score, .2)

    def test_partial_and_contradictory_results(self):
        cases = [('VCF: no calls; 3,081 records file-wide', 1, True),
                 ('VCF: 0 overlaps out of 3,081 records file-wide', 1, True),
                 ('VCF: 2 overlaps out of 3,081 records file-wide', .8, False),
                 ('VCF: no calls when considering mates', 1, True),
                 ('VCF: 2 calls when considering mates', .8, False),
                 ('VCF: no calls; if VCF unavailable, stop', 1, True),
                 ('VCF: 2 calls here; 3,081 records file-wide', .8, False),
                 ('VCF: 3,081 records file-wide', .8, False),
                 ('VCF: if no calls overlap, show an empty lane', .8, False),
                 ('VCF: no calls; a deletion is drawn if present', 1, True)]
        for caption, score, track in cases:
            with self.subTest(caption=caption):
                document = view(lane=caption).replace('y="120"', 'y="120" font-size="10"')
                result = scorer.score_svg_bytes(document.encode(), REFERENCE)
                self.assertEqual(result.score, score, result.notes)
                self.assertEqual(result.checks['track_evidence'], track)
                self.assertTrue(result.checks['graphical_evidence'])
                self.assertTrue(result.checks['coordinate_evidence'])


if __name__ == '__main__':
    unittest.main()
