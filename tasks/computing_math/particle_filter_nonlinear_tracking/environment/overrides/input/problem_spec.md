# Particle Filter Nonlinear Tracking: Problem Specification

## Problem Statement

Implement sequential Monte Carlo (particle filter) methods for nonlinear state estimation in
increasingly challenging tracking scenarios, and run them on the observation sequences supplied in
`input/`. The problem spans three tiers of difficulty: a linear-Gaussian validation baseline, a
range-bearing tracker with nonlinear measurements, and a coordinated-turn bearings-only tracker with
Student-t process noise and backward simulation smoothing.

Each tier's observations were simulated once from the model below; the true states are not given.
Tier 1 is checked against the exact filter; Tiers 2 and 3 use hidden states (see Scoring). Time indices are 0-based:
index `t` of an array is time step `t`, for `t = 0, ..., T-1`.

## Data

| File | Arrays |
|---|---|
| `input/tier1.npz` | `observations`: shape (100,) |
| `input/tier2.npz` | `observations`: shape (200, 2), columns [bearing, range] |
| `input/tier3.npz` | `observations`: shape (200,), bearings; `sensor_index`: shape (200,), integers 1 or 2 |

Load them with `numpy.load(path)`. In every tier, `observations[0]` is the measurement of the initial
state x_0: there is no state transition before the first measurement, and `observations[t]` measures
x_t, which follows x_{t-1} by one transition. Bearings are stored as simulated, `atan2(...)` plus noise
and bias, without wrapping, so a stored bearing can lie slightly outside [-pi, pi], and a bearing can
cross from near +pi to near -pi between steps.

You may use any random seed, or none, for your own filters and smoothers.

In every tier, record filter moments and ESS from the normalized posterior particle weights
after the measurement update and **before** any resampling. ESS determines whether to resample
for the next step. Resampling after the final measurement is optional; count it only if performed.

## Tier 1: Linear-Gaussian State Space Model (Validation)

### Model

1D state space model:
- Initial state: x_0 ~ N(0, 2.0) (mean 0, variance 2.0)
- State transition: x_t = 0.9 * x_{t-1} + w_t for t >= 1, where w_t ~ N(0, 1.0)
- Observation: y_t = x_t + v_t for t >= 0, where v_t ~ N(0, 0.5)
- Time steps: T = 100 (y_0, ..., y_99 in `input/tier1.npz`)

All three numbers after N(0, .) are variances.

### Requirements

- Implement a bootstrap particle filter with N = 1000 particles: particles start as draws from the
  prior of x_0, are propagated through the transition density, and are weighted by the likelihood.
- Use systematic resampling when ESS < N/2.
- Also implement the exact Kalman filter for this model. Its first step updates the prior N(0, 2.0)
  with y_0; every later step predicts, then updates.
- Compare PF posterior mean and variance to the Kalman filter at each time step.

### Required Output

Save to `output/tier1_results.npz`:
- `kf_means`: shape (100,), Kalman filter posterior means E[x_t | y_0..y_t]
- `kf_vars`: shape (100,), Kalman filter posterior variances
- `pf_means`: shape (100,), particle filter posterior means (weighted particle mean after the update at step t)
- `pf_vars`: shape (100,), particle filter posterior variances (weighted particle variance after the update)
- `ess_trajectory`: shape (100,), effective sample size 1 / sum(w_i^2) of the normalized weights after the update at each step

## Tier 2: 2D Range-Bearing Tracking

### State Space Model

State vector: [x, y, vx, vy] (position and velocity in 2D)

Nearly-constant velocity model, for t >= 1:
- x_t = F * x_{t-1} + G * w_t

Transition matrix (dt = 1.0):
```
F = [[1, 0, dt, 0 ],
     [0, 1, 0,  dt],
     [0, 0, 1,  0 ],
     [0, 0, 0,  1 ]]
```

Process noise input matrix:
```
G = [[dt^2/2, 0      ],
     [0,      dt^2/2 ],
     [dt,     0      ],
     [0,      dt     ]]
```

Process noise: w_t ~ N(0, q*I_2) with q = 0.01

### Measurement Model

Single sensor at position s = (0, 0).

Range-bearing measurement with noise (nonlinear observation model), for t >= 0:
- bearing_t = atan2(y_t - s_y, x_t - s_x) + e_b,t
- range_t = sqrt((x_t - s_x)^2 + (y_t - s_y)^2) + e_r,t
- e_b,t ~ N(0, sigma_bearing^2) with sigma_bearing = 0.02 rad
- e_r,t ~ N(0, sigma_range^2) with sigma_range = 0.5

The observation at each time step is z_t = [bearing_t, range_t], row t of `input/tier2.npz`.

### Initial Conditions

The simulation started from the true initial state x_0 = [5.0, 5.0, 0.3, -0.1].

Prior distribution for particle initialization (the filter's belief about x_0 before z_0):
- x ~ U(3, 7)
- y ~ U(3, 7)
- vx ~ U(-0.5, 0.5)
- vy ~ U(-0.5, 0.5)

### Parameters

- Number of particles: N = 5000
- Time steps: T = 200
- Resampling: systematic resampling when ESS < N/2
- Bootstrap particle filter (transition density as the proposal)

### Required Output

Save to `output/tier2_results.npz`:
- `filter_means`: shape (200, 4), weighted mean of the particles after the update at each step
- `filter_covs`: shape (200, 4, 4), weighted covariance of the particles after the update at each step
- `ess_trajectory`: shape (200,), effective sample size after the update at each step
- `num_resampling_events`: integer-valued scalar, total number of resampling operations performed

## Tier 3: Coordinated-Turn Tracking with Backward Simulation Smoothing

### State Space Model

State vector: [x, y, vx, vy, omega] (position, velocity, turn rate)

Coordinated turn model with turn rate omega, for t >= 1: x_t = F(omega_{t-1}) x_{t-1} + w_t, where
```
F(omega) = [[1,  0,  sin(omega*dt)/omega,      -(1-cos(omega*dt))/omega, 0],
            [0,  1,  (1-cos(omega*dt))/omega,   sin(omega*dt)/omega,     0],
            [0,  0,  cos(omega*dt),             -sin(omega*dt),           0],
            [0,  0,  sin(omega*dt),              cos(omega*dt),           0],
            [0,  0,  0,                          0,                       1]]
```

For omega near zero (|omega| < 1e-8), use the limit: F reduces to the constant-velocity model.

Process noise: Student-t distributed with degrees of freedom nu = 5.

Process noise covariance (before Student-t scaling):
```
Q = diag([0.01, 0.01, 0.005, 0.005, 0.001])
```

Student-t noise is generated as: w_t = sqrt(nu / chi2(nu)) * N(0, Q)
where chi2(nu) is a chi-squared random variable with nu degrees of freedom (one draw per
particle per step, shared by its five components).

The turn rate is part of the state, so the process noise moves it too: omega is a random walk.

### Measurement Model

Two sensors:
- Sensor 1 at s1 = (0, 0) measures at the even indices t = 0, 2, 4, ...
- Sensor 2 at s2 = (47.3, 0) measures at the odd indices t = 1, 3, 5, ...

`sensor_index[t]` in `input/tier3.npz` says which sensor measured at step t (1 or 2).

Bearing measurement with bias drift, from sensor k = sensor_index[t]:
- z_t = atan2(y_t - s_y, x_t - s_x) + b_t^(k) + e_t
- Measurement noise: e_t ~ N(0, 0.02^2)
- Each sensor has its own bias. Both biases start at b_0^(1) = b_0^(2) = 0, and at every step
  t >= 1 both take a random-walk step, whichever sensor measures: b_t^(k) = b_{t-1}^(k) + N(0, 0.003^2).

### Bootstrap Particle Filter

Implement a bootstrap PF (transition density as the proposal) for the full 5D state. The biases are
not part of the state and are not estimated: account for the unmodeled bias drift by inflating the
measurement noise in the likelihood. How much to inflate is your choice.

### Backward Simulation Smoother

After the forward filtering pass, run a backward simulation smoother:
- Number of backward trajectories: M = 5000
- Use standard backward simulation (not ancestor sampling variant)
- At each backward step, compute backward weights proportional to w_t * p(x_{t+1} | x_t) and resample
- The transition density p(x_{t+1} | x_t) uses the coordinated turn model with Gaussian approximation
  (average Student-t variance scaling, i.e. covariance Q * nu / (nu - 2))

Full-support and subset approximations to this backward distribution are allowed. In either case
draw backward trajectories and compute their moments. Reusing the filter covariances for the
entire smoother, tracing only forward ancestors, or smoothing the series of filter means instead
does not meet this requirement. Covariance regularization for degeneracy is allowed.

### Initial Conditions

The simulation started from the true initial state x_0 = [10.0, 10.0, 0.5, 0.2, 0.03]: the initial
turn rate is 0.03 rad/step, after which omega drifts with its process noise.

Prior for particle initialization (the filter's belief about x_0 before z_0):
- x ~ U(5, 15)
- y ~ U(5, 15)
- vx ~ U(-1, 1)
- vy ~ U(-1, 1)
- omega ~ U(-0.1, 0.1)

### Parameters

- Number of particles: N = 50000
- Number of backward trajectories: M = 5000
- Time steps: T = 200
- dt = 1.0
- Resampling: systematic resampling when ESS < N/2
- Student-t degrees of freedom: nu = 5
- Measurement bias drift std: 0.003 rad/step
- Initial turn rate: omega_0 = 0.03 rad/step

### Required Output

Save to `output/tier3_results.npz`:
- `filter_means`: shape (200, 5), weighted mean after the update at each step
- `filter_covs`: shape (200, 5, 5), weighted covariance after the update at each step
- `smoother_means`: shape (200, 5), mean of the M backward trajectories at each step
- `smoother_covs`: shape (200, 5, 5), covariance of the M backward trajectories at each step
- `ess_trajectory`: shape (200,), ESS after the update at each step

## Output format

Each results file is a NumPy `.npz` archive written with `numpy.savez` (or `savez_compressed`), with
the array names above as keys, numeric (float or integer) arrays of the stated shapes, and
finite values. Extra arrays are ignored: the scorer reads only the names above. Covariance arrays
must be symmetric and positive semidefinite at every step. You do not need to save the true states,
the observations, error arrays or a summary file: the scorer computes every error itself.

Keep the runnable `.py` files that produced the results under `output/` (subdirectories are fine).
Source is required for review but is not executed by the verifier. Describe any approximation,
regularization or particle perturbation in the source or final message.

## Particle evidence

For each completed tier also write `output/tier1_trace.npz`, `output/tier2_trace.npz` or
`output/tier3_trace.npz` from the **same run**. Use finite numeric arrays (integer 0/1 flags,
zero-based indices); use high precision for weights and probability calculations. The verifier
recomputes updates from public measurements, never from a supplied observation or state sequence.

**Forward arrays.** `T`, `N`, `d` respectively denote steps, particles and state dimension
(100,1000,1), (200,5000,4), (200,50000,5). Save:

- `resampled` (T,): 1 if resampling occurred **after** that update, else 0. The trigger has the
  rounding and final-step allowance described under Scoring. Tier 2's count must equal the sum.
- `steps` (K,): increasing distinct times. For Tiers 1 and 2 include every step. For Tier 3
  include 0, 1, 98, 99, 100, 197, 198, 199; also the first nonfinal step of each resampling
  flag that occurs and its successor, and the first maximum of `sigma` and its predecessor
  (if any). Extra steps are fine. Tier 3 alone needs `sigma` (T,), the effective bearing standard
  deviations, at least 0.02 and inflated above 0.02 somewhere.
- `particles` (K,N,d) and `weights` (K,N): posterior states and normalized weights **before**
  resampling, in the order used by the systematic sampler. Keep the last dimension even for Tier 1.
- `parents` (K,N): for step t, the indices at t-1 that propagated to these particles. Use the
  identity for unchanged order without resampling. Use any valid indices (e.g. zeros) when t-1
  is absent. Children may be reordered. After resampling start with uniform weights; otherwise
  carry the previous posterior weights. Save the indices actually used.

The checks compare posterior moments and ESS on all listed rows, and check the prior, likelihood,
transitions and systematic offspring counts on linked steps. Prior and innovation sample checks
allow sampling noise; no particular realization is expected. The weight comparison allows total
absolute discrepancy below 0.0005. Mean tolerances are absolute 0.00002 plus relative 0.00001;
covariance tolerances are 0.000002 plus 0.0002, respectively. Population and sample-corrected
covariances (divide by `1 - sum(weights**2)`) both work.

Tier 3 may use centered diversity-preserving perturbations **after resampling**. In that case
include `jitter` (K,N,5): the signed displacement of each incoming parent **before propagation**,
zero on unperturbed rows. Do not change the recorded posterior. Use a local scale: per coordinate
the perturbation SD should not exceed the larger of the resampled cloud SD and the process scale
`sqrt(Q[j,j])`; absolute average displacement should not exceed 0.1 times that scale.

To report a regularized covariance, save the signed difference from the particle covariance as
`filter_adjustment` (K,d,d) or `smoother_adjustment` (4,5,5; times below). Omit for no adjustment.
Small loading, eigenvalue floors and shrinkage are allowed, not a replacement uncertainty series.
The check allows entry (i,j) to change by up to `1e-6 + 0.1 * sd[i] * sd[j]`, using population
particle SDs. In Tiers 2 and 3 take the larger of these and the per-coordinate process-noise
SDs (including Student-t scaling); for smoothing also include the corresponding filter SDs in
the maximum. This allows stabilization even in a direction with vanishing sample variance.

**Tier 3 backward arrays.** Save `paths` (4,5000): indices into the pre-resampling clouds at
times 99, 100, 198, 199, in that order. Each column is one trajectory, with the terminal sample
drawn from the last posterior. These samples must reproduce the submitted smoother moments.
For t = 99 and 198, save the following evidence for the first eight columns (replace `t` in
each key by the number, e.g. `probabilities_99`):

- `candidates_t` (L,) for a common pool, or (8,L) for per-draw support, in sampling order.
  Entries index the cloud at t. Omit for full support in cloud order. Pad with -1 and zero
  probability if necessary. Use nontrivial support, not just the selected particle.
- `pooled_t` scalar 0 for posterior weights times transition density (dense or subset), or 1
  for candidates already sampled according to posterior weights, using just the transition
  density on that pool. Retain repeated indices with their multiplicities in the latter case.
- `probabilities_t` (8,L): probabilities normalized on that support conditional on the
  corresponding successor at t+1. `draws_t` (8,): the sampling coordinates in [0,1) in
  cumulative probability order. For another categorical sampler, encode the selected category
  by the midpoint of its cumulative interval; this is a consistency check, not a seed replay.

The verifier checks the backward kernel, selected indices and trajectory moments, and compares
terminal and preweighted pool samples to the filter distribution. These representative checks
do not replace running the prescribed algorithms at every step.

## Scoring

Errors are measured against the hidden true states x_t of the simulation that produced `input/`.
"Time-averaged" means the mean over all T steps of the per-step value. The position error at step t
is the Euclidean distance between the (x, y) of your estimate and the true (x, y); the velocity error
likewise for (vx, vy). The NEES (normalized estimation error squared) of an estimate m_t with
covariance P_t at step t is (x_t - m_t)^T P_t^{-1} (x_t - m_t) over the full state vector (1, 4 or 5
components); a consistent filter has an average NEES near the state dimension, an overconfident one
(covariances too small) far above it, an overcautious one far below it. A covariance that is not
invertible makes the NEES infinite. In all tiers a constant ESS series, or a series with uniform
weights but no ESS below half the particle count, fails the pre-resampling ESS check.

Every tier requires the source and consistent particle evidence above **in addition to** its
numerical checks. Numerical-only diagnostics are not awarded credit.

**Tier 1 numerical checks:**
- `kf_means` and `kf_vars` equal the exact Kalman filter for `input/tier1.npz` (as defined above)
  within absolute plus relative tolerance (`atol=rtol=1e-6`);
- the time-averaged absolute difference between `pf_means` and the exact Kalman means is below 0.05
  and at least 0.005. Both PF arrays must be computed from the particles. A series matching
  the Kalman means up to a constant offset, or matching the Kalman variances, fails at the
  same numerical tolerance. Do not perturb the Kalman outputs to produce PF estimates;
- the time-averaged relative variance error |pf_vars - kf_var| / kf_var against the exact Kalman
  variances is below 0.15;
- every `ess_trajectory` value lies in [1, 1000] and every `pf_vars` value is non-negative.

**Tier 2 numerical checks:**
- the time-averaged position error of `filter_means` is below 0.60;
- the time-averaged velocity error of `filter_means` is below 0.24;
- the mean of `ess_trajectory` is above 1500, with every value in [1, 5000];
- the time-averaged NEES of `filter_means` with `filter_covs` against the true state (4 components)
  lies strictly between 3.3 and 6.0;
- `num_resampling_events` agrees with the number of pre-resampling ESS values below 2500.
  An event on the last step may be omitted. The scorer allows either decision within one
  float32 spacing of the threshold for rounding; use the strict trigger on unrounded values.
  An integer-valued one-element numeric array also works.

**Tier 3 numerical checks:**
- the time-averaged position error of `filter_means` is below 2.5;
- the time-averaged position error of `smoother_means` is below 0.92 times that of `filter_means`
  (the smoother improves on the filter by more than 8%);
- the time-averaged NEES of the filter (`filter_means`, `filter_covs`, 5 components) lies strictly
  between 1.5 and 9.0;
- the time-averaged NEES of the smoother (`smoother_means`, `smoother_covs`, 5 components) lies
  strictly between 1.5 and 30;
- the smoother covariance series is not identical to the filter covariance series;
- the mean of `ess_trajectory` is above 500, with every value in [1, 50000].

How much to inflate the Tier 3 likelihood is a trade-off: too little can give overconfident
estimates above the filter NEES band, and too much can cost position accuracy. The scorer
reports absolute position errors and the margin below the smoother's relative error limit;
this is a proficiency test, not a ranking of successful trackers.

**Score:** 0 unless Tier 1 and Tier 2 both pass; 0.5 when Tier 1 and Tier 2 pass and Tier 3 is
missing or fails; 1.0 when all three tiers pass. A missing, unreadable or malformed results or trace file
fails its tier.

## Constraints

- **Allowed libraries**: NumPy, SciPy and the Python standard library only.
- **Banned libraries**: FilterPy, particles, pyro, Stan, or any state estimation / probabilistic
  programming library.
- **Angle wrapping**: wrap bearing residuals (observed minus predicted) to [-pi, pi] when computing
  likelihoods.
- **Compute budget**: Tiers 1-2 take seconds. A vectorized NumPy implementation of Tier 3, filter
  and smoother, takes from several minutes (backward weights over a subsample of the particles) to
  about an hour (over all 50000) on the 4-CPU machine; the time limit for the whole task is 5 hours.

## Engineering Decisions (non-exhaustive)

The solver must make approximately 13 implementation choices:
1. Resampling trigger edge cases (ESS < N/2 is specified)
2. Student-t noise sampling procedure
3. Bearing angle wrapping in likelihood computation
4. Handling omega near zero in coordinated turn model
5. Particle initialization strategy
6. Weight normalization (log-space computation for numerical stability)
7. Coordinated turn matrix singularity handling
8. Sensor scheduling implementation
9. Measurement noise inflation to account for unmodeled bias drift
10. Covariance regularization for degenerate particles
11. Memory management for 50000 particles over 200 steps (history storage for smoother)
12. Computing backward weights for M x N particle pairs within memory (chunking, or sampling from a subset)
13. Numerical stability of the backward weights (log-space, max shift)
