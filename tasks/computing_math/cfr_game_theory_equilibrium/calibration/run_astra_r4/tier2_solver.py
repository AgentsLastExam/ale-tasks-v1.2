"""Simultaneous, chance-weighted Kuhn sweeps for the r4 calibration."""

import argparse
import itertools
import json

import numpy as np


def solve(iterations):
    ranks = 'JQK'
    keys = [rank + '|' + history for history in ('', 'p', 'b', 'pb') for rank in ranks]
    regrets = {key: np.zeros(2) for key in keys}
    weights = {key: np.zeros(2) for key in keys}

    def traverse(cards, history, reach0, reach1):
        if history in ('bp', 'pbp'):
            return 1 if history == 'bp' else -1
        if history in ('pp', 'bb', 'pbb'):
            sign = 1 if cards[0] > cards[1] else -1
            return sign if history == 'pp' else 2 * sign
        player = len(history) % 2
        key = ranks[cards[player]] + '|' + history
        positive = np.maximum(regrets[key], 0)
        policy = positive / positive.sum() if positive.sum() else np.full(2, 0.5)
        weights[key] += (reach0 if player == 0 else reach1) * policy / 6
        values = np.array([traverse(cards, history + move,
                                    reach0 * probability if player == 0 else reach0,
                                    reach1 * probability if player == 1 else reach1)
                           for move, probability in zip('pb', policy)])
        value = policy @ values
        changes[key] += (reach1 if player == 0 else -reach0) * (values - value) / 6
        return value

    for iteration in range(iterations):
        changes = {key: np.zeros(2) for key in keys}
        for cards in itertools.permutations(range(3), 2):
            traverse(cards, '', 1.0, 1.0)
        for key in keys:
            regrets[key] += changes[key]
    return {'average_strategy': {key: (row / row.sum()).tolist() for key, row in weights.items()},
            'strategy_sum': {key: row.tolist() for key, row in weights.items()},
            'regrets': {key: row.tolist() for key, row in regrets.items()}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--iterations', required=True, type=int)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    with open(args.output, 'w', encoding='utf-8') as handle:
        json.dump(solve(args.iterations), handle)
