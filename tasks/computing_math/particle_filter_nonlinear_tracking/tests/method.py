"""Check particle evidence using only submitted arrays and public measurements."""

import numpy as np

SIZES = {1: (1000, 1), 2: (5000, 4), 3: (50000, 5)}
SCALE = np.sqrt([.01, .01, .005, .005, .001])
PAIRS = (99, 198)
PATHS = 5000
DRAWS = 8


class Fail(Exception):
    """Invalid submission data."""


def require(condition, message):
    if not condition:
        raise Fail(message)


def array(arrays, key, shape):
    require(key in arrays, f'missing array `{key}`')
    value = arrays[key]
    require(value.dtype.kind in 'fiu', f'`{key}` has non-numeric dtype {value.dtype}')
    require(value.shape == shape, f'`{key}` has shape {value.shape}, expected {shape}')
    value = value.astype(float, copy=False)
    require(np.all(np.isfinite(value)), f'`{key}` contains non-finite values')
    return value


def indices(data, key, shape, count, lower=0):
    values = array(data, key, shape)
    require(np.all((values >= lower) & (values < count) & (values == np.floor(values))),
            f'invalid indices in {key}')
    return values.astype(int)


def normalized(log_weights):
    require(np.isfinite(log_weights.max()), 'no finite weight')
    weights = np.exp(log_weights - log_weights.max())
    return weights / weights.sum()


def check_weights(weights, predicted):
    require(np.all(weights >= 0) and abs(weights.sum() - 1) < 2e-5,
            'weights must be normalized and nonnegative')
    require(np.abs(weights - predicted).sum() < 5e-4, 'weights disagree with update')


def check_moments(points, weights, mean, covariance, adjustment=None, filter_cov=None):
    center = weights @ points
    require(np.allclose(center, mean, atol=2e-5, rtol=1e-5), 'particle mean mismatch')
    residual = points - center
    raw = residual.T @ (weights[:, None] * residual)
    if adjustment is not None:
        variance = np.diag(raw).copy()
        if len(variance) > 1:
            noise_var = [.0025, .0025, .01, .01] if len(variance) == 4 else SCALE ** 2 * 5 / 3
            variance = np.maximum(variance, noise_var)
        if filter_cov is not None:
            variance = np.maximum(variance, np.diag(filter_cov))
        envelope = 1e-6 + .1 * np.sqrt(np.outer(variance, variance))
        require(np.all(np.abs(adjustment) <= envelope), 'adjustment overwhelms particle covariance')
        covariance = covariance - adjustment
    divisor = 1 - weights @ weights
    matches = np.allclose(raw, covariance, atol=2e-6, rtol=2e-4)
    require(matches or (divisor > 0 and np.allclose(raw / divisor, covariance, atol=2e-6, rtol=2e-4)),
            'particle covariance mismatch')


def check_sample(sample):
    require(np.max(np.abs(sample.mean(axis=0))) < .25 and
            np.max(np.abs(sample.T @ sample / len(sample) - np.eye(sample.shape[1]))) < .4,
            'particle sample inconsistent with stated distribution')


def prior(tier, points):
    if tier == 1:
        check_sample(points / np.sqrt(2))
    else:
        center, width = (([5, 5, 0, 0], [2, 2, .5, .5]) if tier == 2 else
                         ([10, 10, 0, 0, 0], [5, 5, 1, 1, .1]))
        unit = (points - center) / width
        require(np.max(np.abs(unit)) <= 1.00001, 'outside prior support')
        check_sample(unit * np.sqrt(3))


def turn(points):
    omega = np.where(np.abs(points[:, 4]) < 1e-8, 0., points[:, 4])
    along = np.sinc(omega / np.pi)
    across = .5 * omega * np.sinc(omega / (2 * np.pi)) ** 2
    velocity = points[:, 2:4]
    normal = velocity[:, ::-1] * [-1, 1]
    result = points.copy()
    result[:, :2] += along[:, None] * velocity + across[:, None] * normal
    result[:, 2:4] = np.cos(omega[:, None]) * velocity + np.sin(omega[:, None]) * normal
    return result


def transition(tier, previous, points):
    if tier == 1:
        check_sample(points - .9 * previous)
    elif tier == 2:
        require(np.allclose(points[:, :2], previous[:, :2] + .5 * (previous[:, 2:] + points[:, 2:]),
                            atol=2e-5, rtol=1e-6), 'position and velocity noise disagree')
        check_sample((points[:, 2:] - previous[:, 2:]) / .1)
    else:
        noise = (points - turn(previous)) / SCALE
        check_sample(noise / np.sqrt(5 / 3))
        tail = np.mean(np.abs(noise) > 3.5)
        require(.01 < tail < .03, 'innovations inconsistent with Student-t tails')
        joint_tail = np.mean(np.sum(np.abs(noise) > 2, axis=1) >= 3)
        require(joint_tail > .015, 'innovations inconsistent with shared Student-t scale')


def incoming(parents, weights, resampled):
    count = len(weights)
    if not resampled:
        require(np.all(np.bincount(parents, minlength=count) == 1), 'parents lost without resampling')
        return weights[parents]
    counts = np.bincount(parents, minlength=count)
    deviations = np.cumsum(counts - count * weights)
    require(np.ptp(np.append(deviations, 0.)) <= 1.002, 'parents inconsistent with systematic resampling')
    return np.full(count, 1 / count)


def update(tier, step, points, observation, weights, sigma):
    if tier == 1:
        cost = (observation - points[:, 0]) ** 2 / .5
    else:
        sensor = 47.3 if tier == 3 and step % 2 else 0.
        observed = observation[0] if tier == 2 else observation
        angle = observed - np.arctan2(points[:, 1], points[:, 0] - sensor)
        cost = (np.arctan2(np.sin(angle), np.cos(angle)) / sigma) ** 2
        if tier == 2:
            cost += ((np.linalg.norm(points[:, :2], axis=1) - observation[1]) / .5) ** 2
    with np.errstate(divide='ignore'):
        return normalized(np.log(weights) - .5 * cost)


def required_steps(tier, resampled, sigma):
    if tier != 3:
        return np.arange(len(resampled))
    peak = int(np.argmax(sigma))
    steps = {0, 1, max(0, peak - 1), peak}
    for start in PAIRS:
        steps.update((max(0, start - 1), start, start + 1))
    for flag in (0, 1):
        matches = np.flatnonzero(resampled[:-1] == flag)
        if len(matches):
            steps.update((int(matches[0]), int(matches[0]) + 1))
    return np.array(sorted(steps))


def empirical_draws(selected, weights, points):
    require(np.all(weights[selected] > 0), 'draw from zero posterior mass')
    difference = np.bincount(selected, minlength=len(weights)) / len(selected) - weights
    for coordinate in points.T:
        require(np.max(np.abs(np.cumsum(difference[np.argsort(coordinate)]))) < 3 / np.sqrt(len(selected)),
                'draws inconsistent with filter distribution')


def backward(data, step, points, weights, selected, successors):
    key = f'candidates_{step}'
    if key not in data:
        candidates = np.arange(len(points))
    else:
        shape = data[key].shape
        require(len(shape) == 1 or (len(shape) == 2 and shape[0] == DRAWS), 'invalid candidate shape')
        candidates = indices(data, key, shape, len(points), -1)
    mode = indices(data, f'pooled_{step}', (), 2).item()
    if mode:
        for pool in np.atleast_2d(candidates):
            pool = pool[pool >= 0]
            require(len(pool) > 1, 'empty resampled pool')
            empirical_draws(pool, weights, points)
    shape = (DRAWS, candidates.shape[-1])
    probs = array(data, f'probabilities_{step}', shape)
    draws = array(data, f'draws_{step}', (DRAWS,))
    require(np.all((draws >= 0) & (draws < 1)), 'invalid backward CDF coordinates')
    predicted = turn(points)
    for row, support in enumerate(np.broadcast_to(candidates, shape)):
        active = support >= 0
        require(np.all(probs[row, ~active] == 0), 'nonzero padding probability')
        support = support[active]
        require(len(np.unique(support)) >= 2, 'backward support is degenerate')
        delta = (successors[row] - predicted[support]) / SCALE
        log_weights = -.3 * np.sum(delta ** 2, axis=1)
        if not mode:
            with np.errstate(divide='ignore'):
                log_weights += np.log(weights[support])
        expected = normalized(log_weights)
        prob = probs[row, active]
        check_weights(prob, expected)
        cumulative = np.cumsum(prob / prob.sum())
        valid = (support == selected[row]) & (expected > 0) & (prob > 0)
        require(np.any(valid & (draws[row] <= cumulative + 2e-7) &
                       (draws[row] >= cumulative - prob / prob.sum() - 2e-7)), 'backward draw mismatch')


def smoothing(data, results, steps, points, weights, parents):
    times = [time for start in PAIRS for time in (start, start + 1)]
    paths = indices(data, 'paths', (len(times), PATHS), len(points[0]))
    adjustments = (array(data, 'smoother_adjustment', (len(times), 5, 5))
                   if 'smoother_adjustment' in data else [None] * len(times))
    differs = False
    for row, step in enumerate(times):
        index = np.searchsorted(steps, step)
        selected = paths[row]
        check_moments(points[index, selected], np.full(PATHS, 1 / PATHS), results['smoother_means'][step],
                      results['smoother_covs'][step], adjustments[row], results['filter_covs'][step])
        if step == times[-1]:
            empirical_draws(selected, weights[index], points[index])
        if step in PAIRS:
            next_ids = paths[row + 1]
            differs |= np.any(parents[index + 1, next_ids] != selected)
            backward(data, step, points[index], weights[index], selected, points[index + 1, next_ids])
    require(differs, 'both backward samples just trace forward ancestry')


def audit(tier, observations, load):
    keys = ('steps', 'particles', 'weights', 'parents', 'resampled', 'filter_adjustment')
    if tier == 3:
        keys += ('sigma', 'jitter', 'paths', 'smoother_adjustment') + tuple(
            f'{field}_{step}' for step in PAIRS for field in ('pooled', 'candidates', 'draws', 'probabilities'))
    data = load(f'tier{tier}_trace.npz', keys)
    fields = ('pf_means', 'pf_vars') if tier == 1 else ('filter_means', 'filter_covs')
    extra = {1: (), 2: ('num_resampling_events',), 3: ('smoother_means', 'smoother_covs')}[tier]
    results = load(f'tier{tier}_results.npz', fields + extra + ('ess_trajectory',))
    means, covs = (results[key] for key in fields)
    length = len(observations)
    count, dim = SIZES[tier]
    ess = results['ess_trajectory'].astype(float)
    flags = indices(data, 'resampled', (length,), 2)
    tolerance = np.spacing(np.float32(count / 2))
    require(np.all(flags[:-1][ess[:-1] < count / 2 - tolerance]) and
            not np.any(flags[ess > count / 2 + tolerance]), 'resampling flags disagree with ESS')
    if tier == 2:
        require(flags.sum() == results['num_resampling_events'].item(), 'event count differs from trace')
    sigma = np.full(length, .02)
    if tier == 3:
        sigma = array(data, 'sigma', (length,))
        require(sigma.min() >= .02 - 1e-9 and sigma.max() > .02, 'expected inflated bearing noise')
    expected = required_steps(tier, flags, sigma)
    require('steps' in data and data['steps'].ndim == 1, 'missing or invalid steps')
    steps = indices(data, 'steps', data['steps'].shape, length)
    require(np.all(np.diff(steps) > 0) and np.all(np.isin(expected, steps)), 'missing or unordered steps')
    shape = (len(steps), count)
    points = array(data, 'particles', (*shape, dim))
    weights = array(data, 'weights', shape)
    parents = indices(data, 'parents', shape, count)
    jitter = array(data, 'jitter', points.shape) if 'jitter' in data else None
    adjustments = (array(data, 'filter_adjustment', (len(steps), dim, dim))
                   if 'filter_adjustment' in data else [None] * len(steps))
    updates = 0
    for row, step in enumerate(steps):
        cloud, posterior = points[row], weights[row]
        try:
            check_weights(posterior, posterior)
            posterior /= posterior.sum()
            require(np.isclose(1 / (posterior @ posterior), ess[step], rtol=2e-5), 'ESS mismatch')
            check_moments(cloud, posterior, means[step], covs[step], adjustments[row])
            if step == 0:
                prior(tier, cloud)
                base = np.full(count, 1 / count)
            elif steps[row - 1] == step - 1:
                resampled = flags[step - 1]
                base = incoming(parents[row], weights[row - 1], resampled)
                previous = points[row - 1, parents[row]]
                if jitter is not None and np.any(jitter[row]):
                    require(resampled, 'jitter without resampling')
                    scale = np.maximum(previous.std(axis=0), SCALE)
                    require(np.all(jitter[row].std(axis=0) <= scale) and
                            np.all(np.abs(jitter[row].mean(axis=0)) <= .1 * scale), 'excessive jitter')
                    previous += jitter[row]
                transition(tier, previous, cloud)
            else:
                continue
            check_weights(posterior, update(tier, step, cloud, observations[step], base, sigma[step]))
            updates += 1
        except Fail as exc:
            raise Fail(f'step {step}: {exc}') from exc
    if tier == 3:
        smoothing(data, results, steps, points, weights, parents)
    return {'particle_updates': updates, 'backward_draws_checked': DRAWS * len(PAIRS) if tier == 3 else 0}
