"""Offline regressions for the numerical scorer and the settings gate (no Judge calls)."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import verify
import verify_outputs as scorer
from png_gate import passes


class ScoringTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.output = Path(directory.name)
        self.csv = self.output / 'scene2_stats.csv'

    def test_spatial_error_in_zero_map_planes(self):
        stat, _, target, reference = scorer.load_reference(
            verify.ASSETS / 'statmap_z_2mm.nii.gz', verify.ASSETS)
        self.csv.write_bytes((verify.ASSETS / self.csv.name).read_bytes())
        correct = scorer.score_roi(stat, target, target, reference, self.csv)
        self.assertEqual((correct['score'], correct['mask_mismatched_voxels']), (1, 0))
        wrong = target.copy()
        wrong[:, :, 73:77] = target[:, :, 73:77][:, :, ::-1]
        self.assertEqual(scorer.stats_in_mask(stat, wrong), scorer.stats_in_mask(stat, target))
        result = scorer.score_roi(stat, wrong, target, reference, self.csv)
        self.assertEqual((result['score'], result['mask_score'], result['csv_score']), (0.3, 0, 0.3))
        self.assertEqual(result['mask_mismatched_voxels'], 414)
        self.assertEqual(result['reasons'], ['mask_membership_mismatch'])

    def test_csv_records_not_lines(self):
        stat = np.array([1.234567, 0])
        mask = stat > 0
        reference = scorer.stats_in_mask(stat, mask)
        header = 'roi,max,voxel_count,mean\n'
        row = '"Left,\nROI",1.2346,1,1.2346\n\n'
        for records, expected in [(row, 1), (row + 'stale,4,2,1\n', 0.7), ('', 0.7)]:
            with self.subTest(records=records):
                self.csv.write_text(header + records, encoding='utf-8-sig')
                result = scorer.score_roi(stat, mask, mask, reference, self.csv)
                self.assertEqual(result['score'], expected)
                if expected == 0.7:
                    self.assertEqual(result['reasons'], ['expected_one_stats_row'])

    def test_private_csv_errors_are_not_submission_errors(self):
        statmap = verify.ASSETS / 'statmap_z_2mm.nii.gz'
        with self.assertRaises(FileNotFoundError):
            scorer.load_reference(statmap, self.output)
        self.csv.write_text('mean,max,voxel_count\n1,1,1\n')
        with self.assertRaisesRegex(ValueError, 'disagree'):
            scorer.load_reference(statmap, self.output)

    def test_scorer_failures_do_not_issue_a_reward(self):
        with patch.object(verify, 'OUTPUT', self.output), patch.object(verify, 'check') as judge:
            script = self.output / 'verify_outputs.py'
            with patch.object(verify, 'HERE', self.output):
                script.write_text('print(\'{"score":0}\')\nraise SystemExit(1)\n')
                with self.assertRaises(subprocess.CalledProcessError):
                    verify.verify()
                for stdout in ('', 'bad', '{"score":null}', '{"score":-1}'):
                    script.write_text(f'print({stdout!r})\n')
                    with self.assertRaises(ValueError):
                        verify.verify()
                script.write_text('print(\'{"score":0,"reasons":["empty_mask"]}\')\n')
                self.assertEqual(verify.verify()['reward'], 0)
            judge.assert_not_called()

    def test_visible_settings(self):
        reading = dict(is_slicer_screenshot=True, shows_resample_module=True, readable=True,
                       input_volume='roi_mask_1mm', reference_volume='statmap_z_2mm',
                       interpolation='nearest_neighbor')
        self.assertTrue(passes(reading))
        self.assertFalse(passes(dict(reading, interpolation='linear')))
        self.assertFalse(passes(dict(reading, shows_resample_module=False)))


if __name__ == '__main__':
    unittest.main()
