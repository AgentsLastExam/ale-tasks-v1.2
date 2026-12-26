"""Independent numeric controls for single updates and backward pairs, not tracking runs."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import method
import verify


def summaries(tier, trace):
    means, covs = [], []
    for cloud, weights in zip(trace['particles'], trace['weights']):
        means.append(np.average(cloud, weights=weights, axis=0))
        covs.append(np.cov(cloud.T, aweights=weights, bias=True))
    results = dict(ess_trajectory=1 / (trace['weights'] ** 2).sum(axis=1))
    if tier == 1:
        results.update(pf_means=np.ravel(means), pf_vars=np.ravel(covs))
    else:
        results.update(filter_means=np.array(means), filter_covs=np.array(covs))
        if tier == 2:
            results['num_resampling_events'] = trace['resampled'].sum()
    return results


def check(tier, obs, trace, results):
    def load(name, keys):
        source = trace if 'trace' in name else results
        return {key: np.asarray(source[key]).copy() for key in keys if key in source}
    return method.audit(tier, np.array(obs), load)


def mass(values):
    return values / values.sum()


def model(points):
    xpos, ypos, vx, vy, rate = points.T
    angle = np.sin(rate) / rate
    lateral = (1 - np.cos(rate)) / rate
    return np.stack((xpos + vx * angle - vy * lateral, ypos + vy * angle + vx * lateral,
                     vx * np.cos(rate) - vy * np.sin(rate), vy * np.cos(rate) + vx * np.sin(rate),
                     rate), axis=1)


class MethodChecks(unittest.TestCase):
    def test_scalar_carry(self):
        rng = np.random.default_rng(42)
        cloud = rng.normal(0, np.sqrt(2), 1000)
        next_cloud = .9 * cloud + rng.normal(size=1000)
        first = mass(np.exp(-cloud ** 2))
        likelihood = np.exp(-next_cloud ** 2)
        trace = dict(steps=[0, 1], particles=np.stack([cloud, next_cloud])[..., None],
                     parents=np.tile(np.arange(1000), (2, 1)), resampled=np.zeros(2),
                     weights=np.array([first, mass(first * likelihood)]))
        results = summaries(1, trace)
        self.assertEqual(check(1, [0, 0], trace, results)['particle_updates'], 2)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.enterContext(patch.object(verify, 'OUTPUT', folder))
        (folder / 'source.py').write_text('raise AssertionError()')
        truth = dict(tier1_obs=np.zeros(2), kf_means=np.zeros(2), kf_vars=np.array([.4, .662 / 1.824]))
        results.update(kf_means=truth['kf_means'], kf_vars=truth['kf_vars'])
        np.savez(folder / 'tier1_trace.npz', **trace)
        np.savez(folder / 'tier1_results.npz', **results)
        self.assertEqual(verify.judge(1, verify.tier1, truth)['score'], 1)
        results['pf_means'][1] += .012
        np.savez(folder / 'tier1_results.npz', **results)
        outcome = verify.judge(1, verify.tier1, truth)
        self.assertEqual((outcome['numerical_score'], outcome['score']), (1, 0))
        self.assertRaisesRegex(method.Fail, 'mean mismatch', check, 1, [0, 0], trace, results)
        trace['weights'][1] = mass(likelihood)
        self.assertRaisesRegex(method.Fail, 'weights disagree', check, 1, [0, 0], trace, summaries(1, trace))

    def test_range_bearing_reset(self):
        rng = np.random.default_rng(5)
        points = rng.uniform([3, 3, -.5, -.5], [7, 7, .5, .5], (5000, 4))
        def weights(cloud):
            phase = np.angle(cloud[:, 0] + 1j * cloud[:, 1]) - .8
            distance = np.hypot(*cloud[:, :2].T) - 7
            return mass(np.exp(-1250 * phase ** 2 - 2 * distance ** 2))
        first = weights(points)
        parents = np.searchsorted(first.cumsum(), (np.arange(5000) + .3) / 5000)[::-1]
        noise = rng.normal(0, .1, (5000, 2))
        children = points[parents] + np.column_stack((points[parents, 2:] + noise / 2, noise))
        obs = [[.8, 7], [.8, 7]]
        trace = dict(steps=[0, 1], particles=np.stack([points, children]),
                     parents=np.stack([np.arange(5000), parents]), resampled=np.array([1, 0]),
                     weights=np.stack([first, weights(children)]))
        results = summaries(2, trace)
        self.assertEqual(check(2, obs, trace, results)['particle_updates'], 2)
        rounded = {key: np.asarray(value, dtype=np.float32) for key, value in trace.items()}
        check(2, obs, rounded, results)
        trace['parents'][1, :20] = 0
        self.assertRaisesRegex(method.Fail, 'systematic', check, 2, obs, trace, results)
        trace['parents'][1] = parents
        trace['weights'][1] = mass(first[parents] * weights(children))
        self.assertRaisesRegex(method.Fail, 'weights disagree', check, 2, obs, trace, summaries(2, trace))

    def test_wrap_and_dropped_weights(self):
        points = np.array([[-5., .02, 0, 0], [-5., -.02, 0, 0]])
        prior = np.array([.6, .4])
        expected = method.update(2, 7, points, [np.pi, 5], prior, .02)
        method.check_weights(prior, expected)
        for wrong in ([.5, .5], [1., 0.]):
            self.assertRaisesRegex(method.Fail, 'weights disagree', method.check_weights, np.array(wrong), expected)

    def test_regularized_backward_pair(self):
        self.enterContext(patch.object(method, 'PAIRS', (0,)))
        rng = np.random.default_rng(14)
        count = 50000
        points = rng.uniform([5, 5, -1, -1, -.1], [15, 15, 1, 1, .1], (count, 5))
        first = mass(np.exp(-.5 * ((np.arctan2(points[:, 1], points[:, 0]) - .8) / .04) ** 2))
        parents = np.searchsorted(first.cumsum(), (np.arange(count) + .5) / count)
        jitter = rng.normal(size=points.shape) * [.03, .03, .02, .02, .001]
        process = np.array([.01, .01, .005, .005, .001])
        noise = rng.normal(size=points.shape) * np.sqrt(process * 5 / rng.chisquare(5, (count, 1)))
        children = model(points[parents] + jitter) + noise
        second = mass(np.exp(-.5 * ((np.arctan2(children[:, 1], children[:, 0] - 47.3) - 2.85) / .04) ** 2))
        terminal = rng.choice(count, 5000, p=second)
        support = np.stack([parents[terminal], parents[terminal] ^ 1], axis=1)
        delta = children[terminal, None] - model(points)[support]
        log_prob = np.log(first[support]) - np.sum(delta ** 2 / (2 * process * 5 / 3), axis=2)
        probs = np.exp(log_prob - log_prob.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        draws = rng.random(5000)
        chosen = support[np.arange(5000), (draws > probs[:, 0]).astype(int)]
        trace = dict(steps=[0, 1], particles=np.stack([points, children]), weights=np.stack([first, second]),
                     parents=np.stack([np.arange(count), parents]), resampled=np.array([1, 0]), sigma=[.04, .04],
                     paths=np.stack([chosen, terminal]), jitter=np.stack([np.zeros_like(jitter), jitter]),
                     candidates_0=support[:8], probabilities_0=probs[:8], draws_0=draws[:8], pooled_0=0)
        results = summaries(3, trace)
        sample = [points[chosen], children[terminal]]
        raw = np.stack([np.cov(cloud.T) for cloud in sample])
        trace['smoother_adjustment'] = .01 * (results['filter_covs'] - raw)
        results.update(smoother_means=np.mean(sample, axis=1), smoother_covs=raw + trace['smoother_adjustment'])
        obs = [.8, 2.85]
        self.assertEqual(check(3, obs, trace, results)['backward_draws_checked'], 8)
        for key, value, reason in [('sigma', [.02, .02], 'inflated'), ('jitter', trace['jitter'] * 100, 'jitter'),
                                   ('probabilities_0', np.full((8, 2), .5), 'weights disagree'),
                                   ('paths', trace['paths'][:, :-1], 'shape')]:
            self.assertRaisesRegex(method.Fail, reason, check, 3, obs, trace | {key: value}, results)
        self.assertRaisesRegex(method.Fail, 'mean mismatch', check, 3, obs, trace,
                               results | {'smoother_means': results['filter_means']})
        ancestors = parents[terminal]
        trace['paths'][0] = ancestors
        trace['draws_0'] = probs[:8, 0] / 2
        trace['smoother_adjustment'][0] = 0
        results['smoother_means'][0] = points[ancestors].mean(axis=0)
        results['smoother_covs'][0] = np.cov(points[ancestors].T)
        self.assertRaisesRegex(method.Fail, 'ancestry', check, 3, obs, trace, results)

    def test_dense_and_pooled_backward(self):
        points = np.zeros((2, 5))
        points[:, 0] = [-.1, .1]
        weights = np.array([.75, .25])
        successors = np.zeros((8, 5))
        selected = np.ones(8, dtype=int)
        data = dict(pooled_99=np.array(0), draws_99=np.full(8, .9), probabilities_99=np.tile(weights, (8, 1)))
        method.backward(data, 99, points, weights, selected, successors)
        self.assertRaisesRegex(method.Fail, 'distribution', method.empirical_draws,
                               np.ones(5000, dtype=int), weights, points)
        self.assertRaisesRegex(method.Fail, 'draw mismatch', method.backward, data, 99, points, weights,
                               1 - selected, successors)
        data.update(pooled_99=np.array(1), candidates_99=np.array([0, 0, 0, 1]), probabilities_99=np.full((8, 4), .25))
        method.backward(data, 99, points, weights, selected, successors)
        data['pooled_99'] = np.array(0)
        self.assertRaisesRegex(method.Fail, 'weights disagree', method.backward, data, 99, points, weights,
                               selected, successors)

    def test_process_and_covariance_controls(self):
        rng = np.random.default_rng(21)
        origin = np.zeros((50000, 5))
        separate = rng.standard_t(5, size=origin.shape) * method.SCALE
        self.assertRaisesRegex(method.Fail, 'shared', method.transition, 3, origin, separate)
        normal = rng.normal(size=origin.shape) * method.SCALE * np.sqrt(5 / 3)
        self.assertRaisesRegex(method.Fail, 'tails', method.transition, 3, origin, normal)
        loading = np.eye(5) * 1e-4
        method.check_moments(origin[:2], np.ones(2) / 2, np.zeros(5), loading, loading)
        self.assertRaisesRegex(method.Fail, 'overwhelms', method.check_moments, origin[:2],
                               np.ones(2) / 2, np.zeros(5), np.eye(5), np.eye(5))

    def test_representative_times(self):
        events = np.ones(200, dtype=int)
        events[5] = 0
        sigma = np.full(200, .03)
        sigma[43] = .04
        self.assertEqual(list(method.required_steps(3, events, sigma)),
                         [0, 1, 5, 6, 42, 43, 98, 99, 100, 197, 198, 199])


if __name__ == '__main__':
    unittest.main()
