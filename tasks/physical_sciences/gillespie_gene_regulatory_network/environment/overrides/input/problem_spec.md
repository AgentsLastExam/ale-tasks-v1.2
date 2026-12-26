# Gillespie SSA Gene Regulatory Network -- Problem Specification

## Problem Statement

Implement the Gillespie Stochastic Simulation Algorithm (SSA) to simulate a 3-gene mutual-inhibition regulatory network exhibiting tristability, using only NumPy. Characterize the stochastic dynamics across multiple parameter regimes.

## System Description

### Tier 1: Birth-Death Process (Validation)

A single species X with two reactions:
- Birth: 0 -> X with rate lambda = 100
- Death: X -> 0 with rate gamma = 1.0 per molecule

This system has a known stationary distribution: Poisson(lambda/gamma = 100).

Simulate 10^5 reaction events starting from X(0) = 0 with seed=42. Record all 100,000 events of this run (the time of each event and the population right after it) in `tier1_trace.json`. Compute the mean and population SD with the same weighting, over the full run or after discarding the first 10,000 events.

### Tier 2: Three-Gene Mutual Inhibition Toggle Switch

Three species (A, B, C) mutually inhibit each other via Hill kinetics:

**Production reactions (Hill-type inhibition):**
- 0 -> A with propensity: alpha / (1 + (B/K)^n + (C/K)^n) + basal
- 0 -> B with propensity: alpha / (1 + (A/K)^n + (C/K)^n) + basal
- 0 -> C with propensity: alpha / (1 + (A/K)^n + (B/K)^n) + basal

**Degradation reactions (first-order):**
- A -> 0 with propensity: gamma_A * A
- B -> 0 with propensity: gamma_B * B
- C -> 0 with propensity: gamma_C * C

**Parameters:**
- Hill coefficient: n = 2.73 (non-integer, produces sharper switching than n=2)
- Dissociation constant: K = 20
- Production rate: alpha = 50 (Tier 2 default)
- Basal production rate: basal = 1.0
- Degradation rates (asymmetric): gamma_A = 0.047, gamma_B = 0.083, gamma_C = 0.061
- Random seed: 42
- Initial state (Tier 2 and the Tier 3 scan): A = B = C = 0

These asymmetric degradation rates produce distinct steady-state populations for each species and break the symmetry that would otherwise make states interchangeable. The combination n=2.73 with these specific degradation rates produces a tristability window that has no published characterization.

**Tier 2 requirements:**
- Run 10 independent trajectories of 10^6 events each (seeds 42, 43, ..., 51)
- Record the first 10,000 events of the trajectory with seed 42 (from A = B = C = 0) in `tier2_trace.json`, in the format of `tier3_scan_trace.json` with alpha 50: the time of each event and the state right after it
- Compute time-averaged concentrations for each trajectory, over all of its events from the zero start (event-averaged statistics, each event's state weighted equally, are also accepted, here and wherever the spec asks for means and standard deviations of counts)
- Compute autocorrelation functions at 50 logarithmically-spaced lag values (in units of reaction events, from lag=1 to lag=10000): the lags are `numpy.logspace(0, 4, 50)`; evaluate a trajectory's autocorrelation between whole-event lags by linear interpolation (or round the lags to whole events). For each species, take each trajectory's normalized autocorrelation of its event-by-event count series (its own mean and variance) and average it over the ten trajectories (the pooled estimate, summed autocovariances over summed variances, is accepted too)
- Demonstrate multistability: classify which basins are visited across the trajectory ensemble (the system has 3 deterministic fixed points, but stochastic occupation depends on basin depth and noise)

### Tier 3: Bifurcation Diagram and Tau-Leaping

**Bifurcation scan:**
- Scan alpha over 30 linearly-spaced values from alpha=10 to alpha=100
- For each alpha value, run 5 exact SSA trajectories of 10^6 events each (seeds 42-46); tau-leaping is only for the comparison below
- For each trajectory, classify every event into one of the 3 basins
- Record the first 10,000 events of the scan trajectory at alpha = 100 with seed 42 (from A = B = C = 0) in `tier3_scan_trace.json`: the time of each event and the state right after it
- Report: for each alpha, the fraction of events in each basin (averaged over 5 trajectories), and for each species the mean of the five trajectories' time-averaged counts (`mean_X`) and the standard deviation of all counts of the five trajectories taken together, the spread between trajectories included (`std_X`)

**Basin classification:**
- Basin A-dominant: A > B and A > C (species A has highest count)
- Basin B-dominant: B > A and B > C (species B has highest count)
- Basin C-dominant: C > A and C > B (species C has highest count)
- Classify at each event; fraction = (events in basin) / (total events)
- Ties: when two or more species share the highest count, assign the event to the first of them in the order A, B, C, or leave tie events out and divide by the number of classified events; either way a trajectory's three fractions sum to one

**Tau-leaping acceleration:**
- Implement tau-leaping with the Gillespie-Petzold leap condition (Gillespie and Petzold 2003) at epsilon = 0.03: during a leap, neither the expected change of any propensity nor its standard deviation may exceed epsilon * a_0. A smaller tau is allowed, and so are exact SSA steps when a leap would cover only a few events, as long as at least 100 of the 1,000 steps recorded in `tier3_tau_trace.json` are leaps that fire two or more reactions; `tier3_tau_trace.json` is checked for both terms of this condition for all six propensities at every leap, for Poisson(a_j(x) tau) firings and for non-negative states
- Ensure non-negative populations (reject and halve tau if any species goes negative)
- Compare tau-leaping against exact SSA on 5 parameter points: alpha = 10, 30, 50, 70, 100
- For each comparison: run 5 exact SSA trajectories and 5 tau-leaping trajectories (seeds 42-46 for each method) of 10^6 effective events (reaction firings), report for A, B and C the mean (over the five trajectories) and the standard deviation of all counts of the five trajectories taken together under each method, and the relative error |tau-leaping mean - exact mean| / exact mean
- Initial state: start the exact and the tau-leaping trajectories of a comparison point from the same state, deep inside one basin; report it as `initial_state` [A, B, C]. The exact trajectories must stay in the chosen basin.
- Record the first 1,000 steps of the tau-leaping run at alpha = 50 with seed 42 in `tier3_tau_trace.json`: for each step the state before it, its tau and the number of firings of each channel (births of A, B, C, then deaths of A, B, C). Include any exact SSA steps the method takes, each with its waiting time as tau and its one firing; leave out rejected leaps.
- Timing: `speedup_factor` is the summed wall-clock time of the five exact SSA trajectories divided by the summed wall-clock time of the five tau-leaping trajectories, each trajectory timed on its own on this machine. Tau-leaping must be faster than exact SSA at every comparison point (`speedup_factor` > 1)

## Required Output

### Tier 1 Output: `tier1_results.json`

```json
{
  "birth_death": {
    "num_events": 100000,
    "final_population": <int>,
    "mean_population": <float>,
    "std_population": <float>,
    "theoretical_mean": 100.0,
    "theoretical_std": 10.0,
    "ks_statistic": <float>,
    "ks_pvalue": <float>,
    "seed": 42
  }
}
```

Compare the empirical distribution against Poisson(100) using the 180 post-event counts at events 10,001, 10,501, ..., 99,501 (one-based). Report the two-sided KS distance on the common integer support, including integers absent from the sample. Report the nominal upper-tail probability for that distance. The usual large-sample Kolmogorov approximation (with or without finite-size correction), the iid discrete tail, or a Monte Carlo estimate of that discrete tail is accepted. For Monte Carlo include integer `ks_trials` and `ks_exceedances` in `birth_death` (count distances at least as large; a plus-one correction is allowed). The cutoff remains 1e-5. This is a diagnostic, not an exact test of independent equilibrium samples: event sampling differs from time sampling, states can be dependent and even spacing fixes parity.

### Tier 1 Trace: `tier1_trace.json`

```json
{
  "time": [<100000 floats: the simulation time of events 1, 2, ..., 100000>],
  "population": [<100000 ints: X right after each of those events>]
}
```

Times are cumulative from t = 0 (they never decrease), and the first entry is the first event, not the initial state. In every trace file, write times and taus unrounded (full floating-point precision, as Python's `json` writes them).

### Tier 2 Output: `tier2_results.json`

```json
{
  "parameters": {
    "alpha": 50,
    "n": 2.73,
    "K": 20,
    "gamma_A": 0.047,
    "gamma_B": 0.083,
    "gamma_C": 0.061,
    "basal": 1.0,
    "num_trajectories": 10,
    "events_per_trajectory": 1000000,
    "seeds": [42, 43, 44, 45, 46, 47, 48, 49, 50, 51]
  },
  "trajectory_stats": [
    {
      "seed": 42,
      "run": <exact run record>,
      "mean_A": <float>,
      "mean_B": <float>,
      "mean_C": <float>,
      "std_A": <float>,
      "std_B": <float>,
      "std_C": <float>,
      "fraction_basin_A": <float>,
      "fraction_basin_B": <float>,
      "fraction_basin_C": <float>
    }
  ],
  "ensemble_stats": {
    "grand_mean_A": <float>,
    "grand_mean_B": <float>,
    "grand_mean_C": <float>,
    "grand_std_A": <float>,
    "grand_std_B": <float>,
    "grand_std_C": <float>
  },
  "autocorrelation": {
    "lag_values": [<50 floats, logarithmically spaced from 1 to 10000>],
    "acf_A": [<50 floats, averaged over trajectories>],
    "acf_B": [<50 floats>],
    "acf_C": [<50 floats>]
  },
  "tristability_evidence": {
    "num_basins_visited": <int>,
    "basin_fractions_ensemble": {
      "A_dominant": <float>,
      "B_dominant": <float>,
      "C_dominant": <float>
    }
  }
}
```

`grand_mean_X` is the mean of the ten trajectory means; `grand_std_X` is the standard deviation (ddof = 0) of the ten trajectory means. `num_basins_visited` is the number of basins that dominate (fraction > 0.5) at least one trajectory, and `basin_fractions_ensemble` is the mean of the ten trajectories' fractions.

### Tier 3 Output: `tier3_results.json`

```json
{
  "bifurcation_scan": {
    "alpha_values": [<30 floats from 10 to 100>],
    "basin_fractions": [
      {
        "alpha": <float>,
        "runs": [<five exact run records>],
        "fraction_A": <float>,
        "fraction_B": <float>,
        "fraction_C": <float>,
        "mean_A": <float>,
        "mean_B": <float>,
        "mean_C": <float>,
        "std_A": <float>,
        "std_B": <float>,
        "std_C": <float>
      }
    ]
  },
  "tau_leaping_comparison": {
    "epsilon": 0.03,
    "comparison_points": [
      {
        "alpha": <float>,
        "initial_state": [<int A>, <int B>, <int C>],
        "exact_runs": [<five exact comparison records>],
        "tauleap_runs": [<five tau comparison records>],
        "exact_mean_A": <float>,
        "exact_std_A": <float>,
        "tauleap_mean_A": <float>,
        "tauleap_std_A": <float>,
        "relative_error_mean_A": <float>,
        "exact_mean_B": <float>,
        "exact_std_B": <float>,
        "tauleap_mean_B": <float>,
        "tauleap_std_B": <float>,
        "relative_error_mean_B": <float>,
        "exact_mean_C": <float>,
        "exact_std_C": <float>,
        "tauleap_mean_C": <float>,
        "tauleap_std_C": <float>,
        "relative_error_mean_C": <float>,
        "speedup_factor": <float>
      }
    ]
  }
}
```

### Tier 3 Traces: `tier3_scan_trace.json` and `tier3_tau_trace.json`

```json
{
  "alpha": 100.0,
  "seed": 42,
  "time": [<10000 floats: the simulation time of events 1, 2, ..., 10000>],
  "state": [<10000 [A, B, C] integer triples: the state right after each of those events>]
}
```

```json
{
  "alpha": 50.0,
  "seed": 42,
  "steps": [
    {"state": [<A>, <B>, <C>], "tau": <float>, "firings": [<6 ints: births A, B, C, deaths A, B, C>]}
  ]
}
```

`tier2_trace.json` has the scan trace's format with `"alpha": 50.0`. The first entry of either trace is the first event; the tau trace's first state is the comparison's `initial_state` at alpha 50, and each step's state is the previous state plus its firings.

### Run records in Tier 2 and Tier 3

Keep the following compact evidence from each trajectory in its own row. Do not infer these records from the aggregate results. Use full precision. Records in a list may be in any seed order.

| Fields | Meaning |
| --- | --- |
| `seed`, `events` | Integer seed and actual total reaction firings. Exact runs have 1,000,000 events. |
| `weighting`, `weight`, `sum`, `sumsq` | `"time"` or `"event"`, total weight, and two length-three arrays (A, B, C) of weighted count sums and weighted squared-count sums. For time weighting use the pre-step state and elapsed simulation time. For event weighting use the post-step state and number of firings, including for a leap. |
| `tail` | Last 64 accepted steps in order, each with `state`, `tau` and `firings` as in `tier3_tau_trace.json`. For exact steps `tau` is the individual waiting time and exactly one channel fires. |
| `ties`, `basin_counts`, `excluded` (exact only) | `"firstmax"` or `"exclude"`, three integer counts of classified post-event states, and the number of omitted ties (zero with `firstmax`). |
| `initial_state`, `wall_seconds` (both comparison methods) | Actual starting triple and positive elapsed wall time of this trajectory, measured on the same basis for both methods, excluding pool startup and file writing. |
| `leaps`, `ssa_steps`, `last_batch` (tau only) | Counts of accepted leaps and exact fallback steps; number of firings in the last leap, step or exact fallback batch. Stop at the first batch reaching 1,000,000 firings; include any overshoot. |

Normalize each run by its own weight, then weight the five runs equally for scan and comparison means and pooled population SDs. Likewise average the per-run fractions after handling ties. Exact comparison runs must remain in their starting basin (at least 99.5% of classified events in it in each run; small fluctuations are allowed).

Comparison moments are screened against the selected basin near equilibrium. If the starting transient materially affects those moments, include an optional `transient` object in each affected comparison record with `events`, `weight`, `sum`, `sumsq` for an initial segment of at most 100,000 firings, with the same weighting. Only the equilibrium screen uses the remaining segment. Always include the entire run in the reported moments, errors, basin counts and timings.

### Reusable solver and independent checks

Deliver `gillespie_solver.py` as a self-contained script. Guard the full-job entry point with `if __name__ == '__main__'`. Define `replay(request)` at module level: run one **complete** trajectory using the same code, seed, draw order and averaging conventions as the full job. Return a JSON-serializable dictionary, not file paths. No saved results or other local modules will be available.

The request is a dictionary with `kind`, integer `seed` and boolean `trace`. Except for Tier 1, it also contains `alpha` and `initial_state` (three integers). For the scan, map `alpha` to your own full-precision grid point if needed. Return the following:

| `kind` | Response |
| --- | --- |
| `t1` | `{"trace": {"time": [...], "population": [...]}}`, all 100,000 events. Support other non-negative seeds too. |
| `t2`, `scan` | `{"run": <record>, "trace": {"time": [...], "state": [...]}}`. Include the 10,000-event prefix whenever requested, including for seeds or scan points without a submitted trace. |
| `cmp_exact`, `cmp_tau` | `{"run": <record>}`. For `cmp_tau` with `trace=true`, also include `"trace": {"steps": [...]}` with the 1,000-step prefix. |

When `trace=false`, omit the prefix; do not change the run. Replay records must match the submitted records, including any transient; `wall_seconds` is ignored on replay. Keep full precision. Replay is serial in a fresh, unprivileged Python/NumPy process with one CPU, no network, no child processes, no writable workspace and a 1 GiB address-space limit. Each call has at most 60 seconds, with 480 seconds total for the checks. This does not restrict parallelism in the full job.

Verification checks the full Tier 1 path and an independent seed, samples completed Tier 2 and scan runs (including untraced points), and replays all paired comparison runs. Source credit needs a successful replay, including Tier 1 if a valid full Tier 1 path is supplied. The Tier 2 and scan measurements and comparison each need their own replays. Correct independently checkable outputs retain their credit even if the handoff fails. For comparison, both the reported ratio and the independently measured ratio of summed times must exceed one at each point. The verifier alternates the two methods, using the same machine and runtime, excluding imports, pool startup and prefix collection. Exact equality with reported wall times is not expected. Use comparable work in each method; do not insert delays or precompute trajectories during import.

## Banned Libraries

The following libraries and tools are NOT permitted:
- GillesPy2
- BioSimulator
- StochPy
- COPASI
- StochKit
- Any dedicated stochastic simulation library

**Permitted:** NumPy (for arrays, random number generation, basic math), standard library (json, time, etc.). SciPy is NOT needed and NOT permitted for this task (to prevent using scipy.stats for shortcut distribution sampling).

## Random Number Generation

Use `numpy.random.default_rng(seed)` for all random number generation. This ensures reproducibility. Each trajectory uses its own seed as specified above.

## Convergence and Accuracy

- Tier 1: KS test p-value > 1e-5 against Poisson(100), on the 180 thinned samples
- Tier 2: Trajectory statistics must be reproducible given the same seed (deterministic given seed)
- Tier 3: Tau-leaping relative error in the mean count of each of A, B and C < 5% compared to exact SSA at the same parameter point, and tau-leaping faster than exact SSA (speedup_factor > 1) at every comparison point

## Compute Budget

The tier estimates are illustrative, not minimum runtimes.

- Tier 1: < 1 minute
- Tier 2: 10-30 minutes (10 trajectories x 10^6 events)
- Tier 3: 2-6 hours (150 exact SSA trajectories + tau-leaping comparison)

Total wall-clock limit: 8 hours on a standard 4-core machine at ~3 GHz.
