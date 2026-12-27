"""Offline regression for percentile replay and strict per-patient agreement."""

import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

import method


class ForestReplay(unittest.TestCase):
    def test_tied_predictions(self):
        data = pd.DataFrame({"x": [1, 1, 2, 2, 3, 3]})
        train = np.arange(4)
        labels = pd.DataFrame({"y": [1, 1, 2, 2]})
        recipe = dict(model="extra", target="y", features=["x"], percentile=True)
        fits = []

        def forest(**params):
            fits.append(params["n_jobs"])
            return method.ExtraTreesRegressor(**params)

        with patch.dict(method.MODELS, extra=(forest, method.MODELS["extra"][1])):
            scores = method.replay(recipe, data, labels, train)
        self.assertEqual(fits, [1])
        np.testing.assert_allclose(scores, [0.25, 0.25, 0.75, 0.75, 0.75, 0.75])

    def test_rank_agreement_does_not_excuse_incorrect_scores(self):
        class Cohort:
            holdout = np.arange(100) >= 50

            @staticmethod
            def top(scores, members, size):
                return members[np.argsort(scores[members])[-size:]]

        original = np.arange(100, dtype=float)
        changed = original.copy()
        changed[0] += 0.001
        result = method.compare(Cohort(), changed, original)
        self.assertEqual(result["train_group_changes"], 0)
        self.assertEqual(result["train_score_mismatches"], 1)
        self.assertFalse(result["matched"])
