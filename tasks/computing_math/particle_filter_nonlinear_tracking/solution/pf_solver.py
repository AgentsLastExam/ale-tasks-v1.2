"""Bootstrap filtering and local-support backward simulation; population covariances."""

import numpy as np
from scipy.spatial import cKDTree

PROCESS = np.sqrt([.01, .01, .005, .005, .001])


def predict(points):
    omega = points[:, 4]
    angle = np.where(np.abs(omega) < 1e-8, 0., omega)
    velocity = points[:, 2] + 1j * points[:, 3]
    displacement = velocity * np.exp(.5j * angle) * np.sinc(angle / (2 * np.pi))
    rotated = velocity * np.exp(1j * angle)
    return np.column_stack((points[:, 0] + displacement.real, points[:, 1] + displacement.imag,
                            rotated.real, rotated.imag, omega))


def kalman(observations):
    center, variance = 0., 2.
    history = []
    for measurement in observations:
        gain = variance / (variance + .5)
        center += gain * (measurement - center)
        variance *= 1 - gain
        history.append((center, variance))
        center *= .9
        variance = .81 * variance + 1
    return np.array(history).T


def smooth(rng, history, weights, trace):
    length = len(history)
    paths = np.empty((length, 5000), dtype=np.int32)
    paths[-1] = rng.choice(len(weights[-1]), size=5000, p=weights[-1])
    scale = PROCESS * np.sqrt(5 / 3)
    for step in range(length - 2, -1, -1):
        available = np.flatnonzero(weights[step] > 0)
        tree = cKDTree(predict(history[step, available]) / scale)
        successors = history[step + 1, paths[step + 1]] / scale
        distances, neighbors = tree.query(successors, k=min(512, len(available)), workers=4)
        candidates = available[neighbors]
        scores = np.log(weights[step, candidates]) - .5 * distances ** 2
        probabilities = np.exp(scores - scores.max(axis=1, keepdims=True))
        probabilities /= probabilities.sum(axis=1, keepdims=True)
        draws = rng.random(len(successors))
        columns = np.sum(np.cumsum(probabilities, axis=1) < draws[:, None], axis=1)
        paths[step] = candidates[np.arange(len(columns)), columns]
        if step in (99, 198):
            trace[f'pooled_{step}'] = 0
            trace[f'candidates_{step}'] = candidates[:8].copy()
            trace[f'probabilities_{step}'] = probabilities[:8].copy()
            trace[f'draws_{step}'] = draws[:8].copy()
    sample = history[np.arange(length)[:, None], paths]
    trace['paths'] = paths[[99, 100, 198, 199]]
    return sample.mean(axis=1), np.stack([np.cov(cloud.T, bias=True) for cloud in sample])


def run(tier, rng):
    with np.load(f'input/tier{tier}.npz', allow_pickle=False) as archive:
        obs = archive['observations']
        if tier == 3:
            sensors = archive['sensor_index']
    length = len(obs)
    sigma = np.full(length, .02)
    if tier == 1:
        cloud = rng.normal(0, np.sqrt(2), (1000, 1))
    elif tier == 2:
        cloud = rng.uniform([3, 3, -.5, -.5], [7, 7, .5, .5], (5000, 4))
    else:
        cloud = rng.uniform([5, 5, -1, -1, -.1], [15, 15, 1, 1, .1], (50000, 5))
        sigma = np.sqrt(sigma ** 2 + np.arange(length) * .003 ** 2)
    count, dim = cloud.shape
    particles = np.empty((length, count, dim))
    weights = np.empty((length, count))
    parents = np.tile(np.arange(count, dtype=np.int32), (length, 1))
    means = np.empty((length, dim))
    covs = np.empty((length, dim, dim))
    ess = np.empty(length)
    events = np.zeros(length, dtype=int)
    scores = np.zeros(count)
    for step, observation in enumerate(obs):
        if step:
            if tier == 1:
                cloud = .9 * cloud + rng.normal(size=cloud.shape)
            elif tier == 2:
                noise = rng.normal(0, .1, (count, 2))
                cloud[:, :2] += cloud[:, 2:] + noise / 2
                cloud[:, 2:] += noise
            else:
                noise = rng.normal(size=cloud.shape) * PROCESS
                cloud = predict(cloud) + noise * np.sqrt(5 / rng.chisquare(5, (count, 1)))
        if tier == 1:
            scores -= (cloud[:, 0] - observation) ** 2
        else:
            if tier == 2:
                bearing, radius = observation
                scores -= 2 * (np.hypot(cloud[:, 0], cloud[:, 1]) - radius) ** 2
                origin = 0
            else:
                bearing = observation
                origin = 47.3 if sensors[step] == 2 else 0
            angle = bearing - np.arctan2(cloud[:, 1], cloud[:, 0] - origin)
            scores -= .5 * (((angle + np.pi) % (2 * np.pi) - np.pi) / sigma[step]) ** 2
        scores -= np.max(scores)
        mass = np.exp(scores)
        mass /= mass.sum()
        particles[step], weights[step] = cloud, mass
        means[step] = mass @ cloud
        centered = cloud - means[step]
        covs[step] = (centered.T * mass) @ centered
        ess[step] = 1 / (mass @ mass)
        if ess[step] < count / 2 and step + 1 < length:
            events[step] = 1
            grid = (np.arange(count) + rng.random()) / count
            parents[step + 1] = np.searchsorted(np.cumsum(mass), grid)
            cloud = cloud[parents[step + 1]]
            scores.fill(0.)
    steps = np.arange(length)
    results = dict(ess_trajectory=ess)
    trace = dict(resampled=events)
    if tier == 1:
        results['kf_means'], results['kf_vars'] = kalman(obs)
        results.update(pf_means=means[:, 0], pf_vars=covs[:, 0, 0])
        print('Tier 1 mean and relative variance errors:',
              np.mean(np.abs(means[:, 0] - results['kf_means'])),
              np.mean(np.abs(covs[:, 0, 0] / results['kf_vars'] - 1)))
    else:
        results.update(filter_means=means, filter_covs=covs)
        if tier == 2:
            results['num_resampling_events'] = events.sum()
        else:
            keep = {0, 1, 98, 99, 100, 197, 198, 199}
            for flag in np.unique(events[:-1]):
                first = np.flatnonzero(events[:-1] == flag)[0]
                keep.update((first, first + 1))
            steps = sorted(keep)
            trace['sigma'] = sigma
            results['smoother_means'], results['smoother_covs'] = smooth(rng, particles, weights, trace)
    trace.update(steps=steps, particles=particles[steps], weights=weights[steps], parents=parents[steps])
    np.savez(f'output/tier{tier}_results.npz', **results)
    np.savez(f'output/tier{tier}_trace.npz', **trace)


if __name__ == '__main__':
    for tier in (1, 2, 3):
        run(tier, np.random.default_rng(20000 + tier))
