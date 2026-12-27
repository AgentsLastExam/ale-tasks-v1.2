# American Option Pricing via Monte Carlo: Problem Specification

## Problem Statement

Price American-style options using Monte Carlo simulation with the Longstaff-Schwartz least-squares regression algorithm. The task escalates from a closed-form European option (calibration check) through a single-asset American put where the Black-Scholes formula provably fails, to a multi-asset basket American put with correlated assets and fixed-stop sensitivities (Greeks).

## Background

A European option can only be exercised at expiry T. Its price under geometric Brownian motion (GBM) has the Black-Scholes closed form. An American option can be exercised at any time t in [0, T]. For put options on assets with positive drift, the ability to exercise early has strictly positive value. No closed-form solution exists for American options; numerical methods are required.

The Longstaff-Schwartz (LS) algorithm (2001) prices American options by backward induction through simulated paths. At each exercise date, a cross-sectional regression of discounted future cashflows on current state variables estimates the continuation value. The agent exercises when the immediate payoff exceeds the estimated continuation value. This requires choices about basis functions, in-the-money filtering, and regression design that directly affect accuracy.

Computing Greeks (price sensitivities) for American options is harder than for European options because the exercise boundary itself depends on the parameters. The pathwise method differentiates through the simulated payoffs while freezing the exercise boundary determined by the LS regression.

## Asset Dynamics

Under the risk-neutral measure, each asset follows geometric Brownian motion:

    dS_i(t) = r * S_i(t) * dt + sigma_i * S_i(t) * dW_i(t)

where r is the risk-free rate, sigma_i is the volatility of asset i, and the Brownian motions have correlation:

    dW_i * dW_j = rho_{ij} * dt

For exact log-normal simulation (required):

    S_i(t+dt) = S_i(t) * exp((r - 0.5*sigma_i^2)*dt + sigma_i*sqrt(dt)*Z_i)

where Z = L * epsilon, L is the Cholesky factor of the correlation matrix, and epsilon is a vector of independent standard normals.

Do NOT use Euler discretization of the SDE; use the exact log-normal formula above. Euler discretization introduces discretization bias for GBM.

### Reproducibility and precision

Restart `numpy.random.default_rng(77777)` for each tier. Use float64 standard normals. For 100-step paths, the independent draws must correspond to either C-order `(n_paths, 100)` or `(100, n_paths)`; in Tier 3 append a final axis of length 5 in the stated asset order, before applying Cholesky. Choose the order separately for each tier. Batching, transposing and equivalent ways of accumulating and discounting paths are fine if they preserve the assignment of draws to paths, dates and assets.

For Tier 1 you can use a single terminal draw per path or the 100-step grid. Ordinary sampling and 50,000 antithetic pairs are supported here. For pairs, use 50,000 independent draws (or paths on the grid) and their negatives, and compute uncertainty from the 50,000 **pair means**. In Tiers 2 and 3 use the indicated number of independent paths. Report standard errors of means of **discounted** payoffs including zeros; either population or sample standard deviation is fine.

Prices, standard errors, the Tier 2 exercise profile and the Tier 3 Greeks are checked jointly within each tier against seeded results, not just broad pricing ranges. Keep full precision internally; write the estimates and standard errors to at least four decimal places, Greeks to at least five, and the boundary and its JSON sample to at least cents. No draw-order label or extra files are needed.

## Tier 1: European Put (Black-Scholes Validation)

### Parameters

- S0 = 100, K = 100, r = 0.05, sigma = 0.2, T = 1.0
- Seed: numpy.random.default_rng(77777)

### Task

1. Compute the Black-Scholes closed-form European put price.
2. Compute Black-Scholes Greeks: Delta, Gamma, Vega, Theta.
3. Run a Monte Carlo simulation with 100,000 paths as a validation check.
4. Verify that the MC price falls within 2 standard errors of the BS price.

### Black-Scholes Formulas

For a European put:

    d1 = (log(S0/K) + (r + 0.5*sigma^2)*T) / (sigma*sqrt(T))
    d2 = d1 - sigma*sqrt(T)
    P = K*exp(-r*T)*N(-d2) - S0*N(-d1)

where N(.) is the standard normal CDF.

Greeks for a put:

    Delta = N(d1) - 1
    Gamma = N'(d1) / (S0 * sigma * sqrt(T))
    Vega  = S0 * N'(d1) * sqrt(T)
    Theta = -(S0*N'(d1)*sigma)/(2*sqrt(T)) + r*K*exp(-r*T)*N(-d2)

where N'(.) is the standard normal PDF.

## Tier 2: Single-Asset American Put (Longstaff-Schwartz)

### Parameters

- S0 = 100, K = 110 (in-the-money), r = 0.05, sigma = 0.2, T = 1.0
- N_paths = 100,000
- N_steps = 100 (exercise opportunities)
- Polynomial degree for LS regression: 3
- Seed: numpy.random.default_rng(77777)

### Why Black-Scholes Fails Here

The Black-Scholes formula gives the European put price: approximately 10.68. But for an in-the-money American put, early exercise is optimal when the asset price drops far enough below the strike. The true American put price is approximately 12.00. The early-exercise premium is approximately 1.25, or about 12% of the European price. Using the BS formula to price this American put would result in an error exceeding 1.0 in absolute terms.

### Longstaff-Schwartz Algorithm

1. **Simulate paths**: Generate N_paths price paths with N_steps time steps using exact log-normal GBM. Store the full path matrix of shape (N_paths, N_steps+1).

2. **Initialize at maturity**: Set the cashflow for each path to max(K - S(T), 0).

3. **Backward induction** (from step N_steps-1 down to step 1):
   a. Compute the intrinsic value: max(K - S(t), 0) for each path.
   b. Select in-the-money (ITM) paths: those with positive intrinsic value.
   c. For ITM paths, discount future cashflows to the current time step.
   d. Regress the discounted future cashflows on polynomial basis functions of S(t). Use a polynomial of degree 3 with normalized inputs: let x = (S - mean(S_itm)) / std(S_itm), then use basis [1, x, x^2, x^3]. Solve via numpy.linalg.lstsq.
   e. Compute the continuation value estimate from the regression.
   f. Exercise if intrinsic value > continuation value. Update the cashflow and stopping time.

4. **Price**: Discount all cashflows to time 0 and take the mean.

5. **Standard error**: Compute as std(discounted_cashflows) / sqrt(N_paths).

6. **Exercise boundary**: At each time step, record the highest asset price among paths that exercised. This traces out the estimated early-exercise boundary.

Always report `european_mc_from_paths` as the **discounted** European terminal-payoff mean from these same paths. The early-exercise premium can use that price or `bs_european_put` as the comparator. Tier 3 uses only the discounted same-path European basket price.

### Key Implementation Details

- **ITM filtering**: Only include paths with positive intrinsic value in the regression. Using all paths (including out-of-the-money) degrades the regression fit in the region that matters.
- **Normalization**: Normalize the regressor S(t) before forming polynomial features. Without normalization, the Vandermonde matrix for degree-3 polynomials becomes ill-conditioned when S is around 100.
- **Skip if too few ITM paths**: If fewer than poly_degree+1 paths are ITM at a time step, skip the regression (no exercise at that step).
- **Do not exercise at time 0**: The backward induction runs from step N_steps-1 down to step 1. Time 0 is the pricing time, not an exercise opportunity.

## Tier 3: 5-Asset Basket American Put with Greeks

### Parameters

- N_assets = 5
- S0 = [100, 100, 100, 100, 100]
- sigma = [0.18, 0.22, 0.25, 0.20, 0.28]
- weights = [0.25, 0.20, 0.20, 0.15, 0.20] (basket weights, sum to 1)
- K = 95 (strike on the basket value)
- r = 0.05
- T = 1.0
- rho = 0.3 (equicorrelation between all asset pairs)
- N_paths = 200,000
- N_steps = 100
- Polynomial degree for LS regression: 3
- Seed: numpy.random.default_rng(77777)

### Basket Definition

The basket value at time t is:

    B(t) = sum_{i=1}^{5} w_i * S_i(t)

The put payoff is max(K - B(t), 0).

### Correlated Path Simulation

1. Build the 5x5 equicorrelation matrix: corr[i,j] = rho for i != j, corr[i,i] = 1.
2. Compute its Cholesky factor L.
3. At each time step, generate 5 independent standard normals epsilon, then set Z = L @ epsilon.
4. Update each asset using the exact log-normal formula with Z_i.

Store both the paths (shape: N_paths x (N_steps+1) x N_assets) and the correlated Brownian increments Z (shape: N_paths x N_steps x N_assets). The increments are needed for pathwise Greeks.

### Multi-Asset Longstaff-Schwartz

The regression at each time step uses richer basis functions than the single-asset case:

- Include the basket value B(t) and its powers up to degree poly_degree.
- Include each individual asset price S_i(t) and S_i(t)^2 (normalized).
- Total features: 1 + poly_degree + 2*N_assets (for poly_degree=3 and N_assets=5: 14 features).

Require at least 2 * poly_degree * N_assets + 1 ITM paths to run the regression. Otherwise, skip the time step.

### Greeks at Fixed Exercise Times

Use the same paths and stopping dates as for the American basket price. Keep each path's unbumped LS stopping date tau fixed, using maturity if not exercised early. Average over **all** paths, including zero payoffs and in-the-money payoffs at maturity. The pathwise formulas below give zero contribution when the base payoff is zero.

Alternatively, estimate these derivatives by finite differences. Bump one spot or volatility at a time, reuse the same random draws, and evaluate the discounted put payoff at each path's original stopping date. Do not re-fit LS or apply an exercise rule again to the bumped states: that changes the quantity being measured. Choose bumps small enough for convergence. For either method, the absolute error of each reported delta and vega must be at most **0.1% of the absolute pathwise estimate for the same draw order**.

**Delta_j = dPrice / dS0_j:**

For each path with tau > 0 and positive intrinsic at tau:

    dPayoff/dS0_j = -w_j * S_j(tau) / S0_j

(Because under GBM, S_j(t) is proportional to S0_j with the same random realization.)

    Delta_j = mean over paths of [ exp(-r*tau*dt) * dPayoff/dS0_j ]

**Vega_j = dPrice / dsigma_j:**

    d(log S_j(t)) / d(sigma_j) = -sigma_j * t + BM_j(t)

where BM_j(t) = sum_{s=0}^{t/dt - 1} sqrt(dt) * Z_corr[s, j] is the cumulative correlated Brownian increment for asset j up to time t.

    dS_j(t)/dsigma_j = S_j(t) * (-sigma_j * t + BM_j(t))
    dPayoff/dsigma_j = -w_j * dS_j(tau)/dsigma_j

    Vega_j = mean over paths of [ exp(-r*tau*dt) * dPayoff/dsigma_j ]

### Consistency Checks

1. **Early-exercise premium**: The American basket put price must exceed the European basket put price (computed from the same paths by only exercising at T). The premium must be positive.
2. **Delta signs**: All Deltas should be negative (put option on a basket; higher asset prices reduce put value).
3. **Vega signs**: All Vegas should be positive (higher volatility increases option value).
4. **Weighted delta sum**: sum_i(w_i * S0_i * Delta_i) provides a dimensional consistency check on the magnitude of the price.

## Required Output

### 1. results.json

```json
{
  "tier1": {
    "S0": 100.0, "K": 100.0, "r": 0.05, "sigma": 0.2, "T": 1.0,
    "bs_price": <float>,
    "bs_delta": <float>,
    "bs_gamma": <float>,
    "bs_vega": <float>,
    "bs_theta": <float>,
    "mc_price": <float>,
    "mc_stderr": <float>,
    "mc_n_paths": 100000,
    "mc_within_2se": <bool>
  },
  "tier2": {
    "S0": 100.0, "K": 110.0, "r": 0.05, "sigma": 0.2, "T": 1.0,
    "n_paths": 100000, "n_steps": 100, "poly_degree": 3,
    "bs_european_put": <float>,
    "american_put_price": <float>,
    "american_put_se": <float>,
    "european_mc_from_paths": <float>,
    "early_exercise_premium": <float>,
    "premium_positive": <bool>,
    "bs_underestimates": <bool>,
    "exercise_boundary_sample": [<10 entries: boundary[0], boundary[10], ..., boundary[90]; use null for NaN>]
  },
  "tier3": {
    "n_assets": 5,
    "S0": [100.0, 100.0, 100.0, 100.0, 100.0],
    "sigma": [0.18, 0.22, 0.25, 0.20, 0.28],
    "weights": [0.25, 0.20, 0.20, 0.15, 0.20],
    "K": 95.0, "r": 0.05, "T": 1.0, "rho": 0.3,
    "n_paths": 200000, "n_steps": 100, "poly_degree": 3,
    "american_basket_put_price": <float>,
    "american_basket_put_se": <float>,
    "european_basket_put_mc": <float>,
    "early_exercise_premium": <float>,
    "deltas": [<float>, <float>, <float>, <float>, <float>],
    "vegas": [<float>, <float>, <float>, <float>, <float>],
    "weighted_delta_sum": <float>
  }
}
```

### 2. exercise_boundary_tier2.npy

NumPy array of shape (N_steps,) containing the estimated exercise boundary for the Tier 2 American put. Record the highest price among exercising paths, or NaN when there is no exercise. Use dates 0–99 (date 0 is NaN) or 1–100 (maturity may be left NaN if recording only early exercise). You may record exercise decisions during backward induction or use final stopping times. In either case, take the JSON sample from the actual saved array at indices 0, 10, …, 90, using null for NaN.

## Self-Check Before Submitting

1. **Tier 1**: Verify BS price is approximately 5.57. Verify MC price is within 2 standard errors of BS price. Verify Delta is approximately -0.36.
2. **Tier 2**: Verify BS European put is approximately 10.68. Verify American put price is approximately 12.00. Verify early-exercise premium is positive and approximately 1.0-1.5. Verify the exercise boundary is monotonically increasing (roughly) from around 90 at early times toward the strike as expiry approaches.
3. **Tier 3**: Verify all Deltas are negative. Verify all Vegas are positive. Verify the American basket price exceeds the European basket price.

## Constraints

- Python 3.10+, NumPy >= 1.24, SciPy >= 1.10
- **No financial libraries**: QuantLib, py_vollib, or any specialized option pricing package is banned
- No automatic differentiation libraries (torch, jax, tensorflow)
- Wall-clock limit: 5 hours on a standard 4-core machine at ~3 GHz
