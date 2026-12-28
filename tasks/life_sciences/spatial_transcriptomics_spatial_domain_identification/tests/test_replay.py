"""Fast tests for evidence matching, without a model or private references."""

import unittest

import numpy as np
import umap_evidence as evidence
from score_spatial_domains import CandidateError


class ReplayChecks(unittest.TestCase):
    def test_partition_and_barcode_alignment(self):
        labels = "barcode,predicted_label\nA,0\nB,0\nC,1\nD,1\n"
        cloud = "barcode,UMAP1,UMAP2\nD,4,5\nB,5,4\nA,3,1\nC,8,9\n"
        rows = b"C,a,3,4\nA,b,0,4\nD,a,2,1\nB,b,7,8\n"
        _, indices = evidence.prepare(rows, labels, cloud)
        self.assertEqual(indices, [2, 3, 1, 0])
        for wrong in [
            rows.replace(b"C,a", b"C,b"),
            rows + rows[:8],
            rows.replace(b"3,4", b"nan,4"),
            rows.replace(b"A,", b"Z,"),
        ]:
            with self.subTest(wrong=wrong), self.assertRaises(CandidateError):
                evidence.prepare(wrong, labels, cloud)

    def test_projection_is_not_byte_equality(self):
        rng = np.random.default_rng(18)
        cloud = rng.normal(size=(500, 2))
        display = np.round(5 - 3 * cloud[:, ::-1], 3)
        self.assertTrue(evidence.compare(cloud, display)["passed"])
        self.assertTrue(
            evidence.compare(cloud, cloud + rng.normal(0, 0.02, cloud.shape))["passed"]
        )
        self.assertFalse(evidence.compare(cloud, cloud[::-1])["passed"])
        self.assertFalse(evidence.compare(cloud, cloud**2)["passed"])
        with self.assertRaises(CandidateError):
            evidence.compare(cloud, np.zeros_like(cloud))
