"""Offline regressions for the variant-137 numerical scorer."""
from pathlib import Path
import unittest

import numpy as np

from evaluate import load_points, score


SCALE = np.array([1., 1., 4.])
ROUNDED = Path(__file__).resolve().parents[1] / 'calibration/alt-gt-voxel-centres/assets/points.npz'
REFERENCE = Path(__file__).resolve().parent / 'assets/gt/137_gt.h5'


def check_rounded_pair(rounded, reference, scale, seeds):
    prefix = rounded.copy()
    prefix[663:] = np.nan
    continued = prefix.copy()
    continued[663:, 1] = rounded[663:, 1]
    for pred, expected, hits in (
        (prefix, (0.7897919, 0.7158437, 0.7787214, 0.7607424), 16968),
        (continued, (0.7902795, 0.7284500, 0.7864417, 0.7678605), 17438),
    ):
        pred[seeds] = reference[seeds]
        result = score(pred, reference, scale, seeds)
        np.testing.assert_allclose((result.s_L1, result.s_P3, result.s_NN, result.final),
                                   expected, rtol=0, atol=1e-6)
        np.testing.assert_equal([result.stats[key] for key in ('TP', 'FP', 'WrongLoc', 'FN')],
                                [hits, 0, 0, 30439 - hits])
        np.testing.assert_equal([result.stats[key] for key in ('fwd_nn_matches', 'rev_nn_matches')],
                                [hits, hits])
        np.testing.assert_equal(result.stats['rev_nn_acc'], hits / 30439)


class TrackingScoreTests(unittest.TestCase):
    def setUp(self):
        self.reference = np.full((4, 31, 3), np.nan, dtype=np.float32)
        self.reference[:3, 1:] = [[5 * slot, 1, 1] for slot in range(30)]
        self.pred = self.reference.copy()

    def evaluate(self):
        return score(self.pred, self.reference, SCALE, [0])

    def test_one_recovery_in_previously_empty_frame(self):
        self.pred[2] = np.nan
        first = self.evaluate()
        self.assertEqual(first.s_NN, 0.75)
        self.assertEqual(first.stats['n_gt_frames_without_pred'], 1)
        self.pred[2, 1] = self.reference[2, 1]
        second = self.evaluate()
        self.assertEqual(second.stats['n_gt_frames_without_pred'], 0)
        self.assertEqual(second.stats['fwd_nn_acc'], 1)
        self.assertAlmostEqual(second.stats['rev_nn_acc'], 31 / 60)
        self.assertGreater(second.s_NN, first.s_NN)
        self.assertGreater(second.final, first.final)

    def test_unequal_frame_sizes_and_wrong_identity(self):
        self.reference[2, 3:] = np.nan
        self.pred[2, 1:] = np.nan
        self.pred[2, 1] = self.reference[2, 2]
        result = self.evaluate()
        self.assertAlmostEqual(result.stats['fwd_nn_acc'], 30 / 31)
        self.assertAlmostEqual(result.stats['rev_nn_acc'], 31 / 32)
        self.assertEqual(result.stats['WrongLoc'], 1)
        self.assertEqual(result.stats['FN'], 1)

    def test_extra_in_unannotated_frame(self):
        self.assertEqual(self.evaluate().final, 1)
        self.pred[3, 1] = self.reference[1, 1]
        result = self.evaluate()
        self.assertEqual(result.stats['FP'], 1)
        self.assertAlmostEqual(result.stats['fwd_nn_acc'], 60 / 61)
        self.assertEqual(result.stats['rev_nn_acc'], 1)
        self.assertLess(result.final, 1)

    def test_threshold_wrong_location_and_partial_triple(self):
        self.pred[1, 1, 1] += 3
        self.pred[1, 2, 2] += 1
        self.pred[1, 3, 2] = np.nan
        result = self.evaluate()
        self.assertEqual(result.stats['TP'], 58)
        self.assertEqual(result.stats['WrongLoc'], 1)
        self.assertEqual(result.stats['wrong_loc_z_alone_over_threshold'], 1)
        self.assertEqual(result.stats['FN'], 1)
        self.assertAlmostEqual(result.s_P3, 116 / 118)

    def test_rotated_indices(self):
        self.pred[1:, 1:] = np.roll(self.reference[1:, 1:], 1, axis=1)
        result = self.evaluate()
        self.assertEqual(result.s_NN, 0)
        self.assertEqual(result.final, 0)

    def test_empty_directions_and_seed_exclusion(self):
        self.pred[1:] = np.nan
        result = self.evaluate()
        self.assertEqual(result.stats['FN'], 60)
        self.assertEqual((result.s_NN, result.final), (0, 0))
        self.reference[1:] = np.nan
        self.assertEqual(self.evaluate().final, 0)

    @unittest.skipUnless(ROUNDED.is_file() and REFERENCE.is_file(), 'requires staged task assets')
    def test_rounded_fixture_prefix_and_continuation(self):
        reference, scale = load_points(str(REFERENCE), 'points_full')
        with np.load(ROUNDED, allow_pickle=False) as archive:
            check_rounded_pair(archive['points'], reference, scale, [132, 1109, 1253])


if __name__ == '__main__':
    unittest.main()
