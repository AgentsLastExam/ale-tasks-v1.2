#!/usr/bin/env python3
"""
Reference solver for American Option Pricing via Longstaff-Schwartz Monte Carlo.

Tiers:
  1. European put -- Black-Scholes closed-form validation.
  2. Single-asset American put (ITM) -- Longstaff-Schwartz with 100K paths.
  3. 5-asset basket American put with correlated GBM + pathwise Greeks.

Banned libraries: QuantLib, py_vollib, or any financial library.
Dependencies: numpy, scipy only.

Author: reference implementation for Agent-HLE task 14.
"""

import json
import time
import numpy as np
from scipy.stats import norm
from pathlib import Path

EVIDENCE = {}


def summary(value):
    array = np.asarray(value, dtype=float)
    quantiles = np.quantile(array, [0.01, 0.10, 0.50, 0.90, 0.99])
    return [float(np.mean(array)), float(np.std(array)), *[float(x) for x in quantiles]]


# ---------------------------------------------------------------------------
# Tier 1: Black-Scholes European Put
# ---------------------------------------------------------------------------

def black_scholes_put(S0, K, r, sigma, T):
    """Closed-form Black-Scholes European put price."""
    d1 = (np.log(S0 / K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
    d2 = d1 - sigma * np.sqrt(T)
    price = K * np.exp(-r * T) * norm.cdf(-d2) - S0 * norm.cdf(-d1)
    return price, d1, d2


def bs_greeks(S0, K, r, sigma, T, d1, d2):
    """Closed-form Black-Scholes Greeks for a European put."""
    delta = norm.cdf(d1) - 1.0  # put delta
    gamma = norm.pdf(d1) / (S0 * sigma * np.sqrt(T))
    vega = S0 * norm.pdf(d1) * np.sqrt(T)  # per unit sigma
    theta = (-(S0 * norm.pdf(d1) * sigma) / (2.0 * np.sqrt(T))
             + r * K * np.exp(-r * T) * norm.cdf(-d2))
    return {"delta": delta, "gamma": gamma, "vega": vega, "theta": theta}


def mc_european_put(S0, K, r, sigma, T, n_paths, seed):
    """Monte Carlo European put for validation against BS."""
    rng = np.random.default_rng(seed)
    Z = rng.standard_normal(n_paths)
    ST = S0 * np.exp((r - 0.5 * sigma**2) * T + sigma * np.sqrt(T) * Z)
    EVIDENCE["tier1_terminal_summary"] = summary(ST)
    payoffs = np.maximum(K - ST, 0.0)
    price = np.exp(-r * T) * np.mean(payoffs)
    se = np.exp(-r * T) * np.std(payoffs) / np.sqrt(n_paths)
    return price, se


def run_tier1():
    """Tier 1: European put pricing via Black-Scholes and MC validation."""
    S0, K, r, sigma, T = 100.0, 100.0, 0.05, 0.2, 1.0
    seed = 77777

    bs_price, d1, d2 = black_scholes_put(S0, K, r, sigma, T)
    greeks = bs_greeks(S0, K, r, sigma, T, d1, d2)

    # MC validation with 100K paths
    mc_price, mc_se = mc_european_put(S0, K, r, sigma, T, 100_000, seed)

    results = {
        "S0": S0, "K": K, "r": r, "sigma": sigma, "T": T,
        "bs_price": float(bs_price),
        "bs_delta": float(greeks["delta"]),
        "bs_gamma": float(greeks["gamma"]),
        "bs_vega": float(greeks["vega"]),
        "bs_theta": float(greeks["theta"]),
        "mc_price": float(mc_price),
        "mc_stderr": float(mc_se),
        "mc_n_paths": 100_000,
        "mc_within_2se": bool(abs(mc_price - bs_price) < 2 * mc_se),
    }
    print(f"Tier 1  BS price = {bs_price:.6f}")
    print(f"Tier 1  MC price = {mc_price:.6f} +/- {mc_se:.6f}")
    print(f"Tier 1  |MC - BS| = {abs(mc_price - bs_price):.6f}, 2*SE = {2*mc_se:.6f}")
    return results


# ---------------------------------------------------------------------------
# Tier 2: Single-asset American put via Longstaff-Schwartz
# ---------------------------------------------------------------------------

def simulate_gbm_paths(S0, r, sigma, T, n_steps, n_paths, seed):
    """
    Simulate GBM paths using exact log-normal discretization.

    Returns array of shape (n_paths, n_steps+1) where column 0 is S0.
    """
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    # Exact log-normal: S(t+dt) = S(t) * exp((r - 0.5*sigma^2)*dt + sigma*sqrt(dt)*Z)
    Z = rng.standard_normal((n_paths, n_steps))
    log_increments = (r - 0.5 * sigma**2) * dt + sigma * np.sqrt(dt) * Z
    log_S = np.zeros((n_paths, n_steps + 1))
    log_S[:, 0] = np.log(S0)
    log_S[:, 1:] = np.log(S0) + np.cumsum(log_increments, axis=1)
    return np.exp(log_S)


def longstaff_schwartz(paths, K, r, T, poly_degree=3):
    """
    Longstaff-Schwartz algorithm for American put option.

    Parameters
    ----------
    paths : ndarray, shape (n_paths, n_steps+1)
        Simulated asset price paths. Column 0 is time 0.
    K : float
        Strike price.
    r : float
        Risk-free rate.
    T : float
        Time to maturity.
    poly_degree : int
        Degree of polynomial basis for regression.

    Returns
    -------
    price : float
        American put price estimate.
    se : float
        Standard error of the estimate.
    exercise_boundary : ndarray, shape (n_steps,)
        Estimated exercise boundary at each time step.
    """
    n_paths, n_cols = paths.shape
    n_steps = n_cols - 1
    dt = T / n_steps

    # Cash flow matrix: holds the discounted payoff at the stopping time for each path
    # We work backwards in time.
    cashflows = np.zeros(n_paths)
    stop_time = np.full(n_paths, n_steps, dtype=int)

    # At maturity
    payoff_T = np.maximum(K - paths[:, -1], 0.0)
    cashflows[:] = payoff_T
    stop_time[:] = n_steps

    exercise_boundary = np.full(n_steps, np.nan)

    # Backward induction
    for t in range(n_steps - 1, 0, -1):
        S_t = paths[:, t]
        intrinsic = np.maximum(K - S_t, 0.0)

        # Only consider in-the-money paths for regression
        itm = intrinsic > 0
        if itm.sum() < poly_degree + 1:
            # Not enough ITM paths for regression; do not exercise
            continue

        # Discounted future cashflows for ITM paths
        # Discount from their stop_time to time t
        disc_cf = cashflows[itm] * np.exp(-r * dt * (stop_time[itm] - t))

        # Regression: fit polynomial of S_t to discounted future cashflows
        S_itm = S_t[itm]

        # Normalize for numerical stability
        S_mean = np.mean(S_itm)
        S_std = np.std(S_itm)
        if S_std < 1e-12:
            S_std = 1.0
        S_norm = (S_itm - S_mean) / S_std

        # Polynomial basis: 1, x, x^2, ..., x^poly_degree
        basis = np.column_stack([S_norm**k for k in range(poly_degree + 1)])

        # Least squares regression
        coeffs, _, _, _ = np.linalg.lstsq(basis, disc_cf, rcond=None)
        continuation_value = basis @ coeffs

        # Exercise if intrinsic value > continuation value
        exercise = intrinsic[itm] > continuation_value

        # Update cashflows and stop times for exercised paths
        itm_indices = np.where(itm)[0]
        exercise_indices = itm_indices[exercise]
        cashflows[exercise_indices] = intrinsic[exercise_indices]
        stop_time[exercise_indices] = t

        # Estimate exercise boundary: max S among exercised, or min ITM S if none
        if exercise.any():
            exercise_boundary[t] = np.max(S_t[exercise_indices])
        else:
            exercise_boundary[t] = np.nan

    # Discount all cashflows to time 0
    discounted = cashflows * np.exp(-r * dt * stop_time)
    price = np.mean(discounted)
    se = np.std(discounted) / np.sqrt(n_paths)

    return price, se, exercise_boundary, stop_time


def run_tier2():
    """Tier 2: American put via Longstaff-Schwartz, demonstrating BS failure."""
    S0, K, r, sigma, T = 100.0, 110.0, 0.05, 0.2, 1.0
    n_paths = 100_000
    n_steps = 100
    seed = 77777
    poly_degree = 3

    t0 = time.time()

    # Black-Scholes European put (wrong answer for American)
    bs_euro, _, _ = black_scholes_put(S0, K, r, sigma, T)

    # Simulate paths
    paths = simulate_gbm_paths(S0, r, sigma, T, n_steps, n_paths, seed)
    EVIDENCE["tier2_terminal_summary"] = summary(paths[:, -1])

    # Longstaff-Schwartz
    am_price, am_se, ex_boundary, stop_time = longstaff_schwartz(paths, K, r, T, poly_degree)
    EVIDENCE["tier2_boundary_summary"] = summary(ex_boundary[np.isfinite(ex_boundary)])
    EVIDENCE["tier2_stop_time_histogram"] = [
        float(x) for x in np.bincount(stop_time, minlength=n_steps + 1) / n_paths
    ]

    # European put from same paths (for early-exercise premium calculation)
    payoff_T = np.maximum(K - paths[:, -1], 0.0)
    euro_mc = np.exp(-r * T) * np.mean(payoff_T)

    early_exercise_premium = am_price - euro_mc

    elapsed = time.time() - t0

    results = {
        "S0": S0, "K": K, "r": r, "sigma": sigma, "T": T,
        "n_paths": n_paths, "n_steps": n_steps, "poly_degree": poly_degree,
        "bs_european_put": float(bs_euro),
        "american_put_price": float(am_price),
        "american_put_se": float(am_se),
        "european_mc_from_paths": float(euro_mc),
        "early_exercise_premium": float(early_exercise_premium),
        "premium_positive": bool(early_exercise_premium > 0),
        "bs_underestimates": bool(bs_euro < am_price - 2 * am_se),
        "exercise_boundary_sample": [float(x) if not np.isnan(x) else None
                                      for x in ex_boundary[::10]],
        "wall_time_seconds": float(elapsed),
    }

    print(f"Tier 2  BS European put  = {bs_euro:.4f}")
    print(f"Tier 2  American put (LS)= {am_price:.4f} +/- {am_se:.4f}")
    print(f"Tier 2  Euro MC (paths)  = {euro_mc:.4f}")
    print(f"Tier 2  Early-ex premium = {early_exercise_premium:.4f}")
    print(f"Tier 2  BS underestimates American by {am_price - bs_euro:.4f}")
    print(f"Tier 2  wall time = {elapsed:.1f}s")

    return results, ex_boundary


# ---------------------------------------------------------------------------
# Tier 3: 5-asset basket American put with correlated GBM + Greeks
# ---------------------------------------------------------------------------

def cholesky_correlation(n_assets, rho):
    """Build Cholesky factor of equicorrelation matrix."""
    corr = np.full((n_assets, n_assets), rho)
    np.fill_diagonal(corr, 1.0)
    L = np.linalg.cholesky(corr)
    return L


def simulate_correlated_gbm(S0_vec, r, sigma_vec, T, n_steps, n_paths, rho, seed):
    """
    Simulate correlated GBM paths for multiple assets.

    Returns array of shape (n_paths, n_steps+1, n_assets).
    Uses exact log-normal discretization with Cholesky decomposition.
    """
    n_assets = len(S0_vec)
    rng = np.random.default_rng(seed)
    dt = T / n_steps
    L = cholesky_correlation(n_assets, rho)

    # Generate independent normals, then correlate
    Z_indep = rng.standard_normal((n_paths, n_steps, n_assets))
    Z_corr = Z_indep @ L.T  # shape (n_paths, n_steps, n_assets)

    sigma_arr = np.array(sigma_vec)
    S0_arr = np.array(S0_vec)

    log_S = np.zeros((n_paths, n_steps + 1, n_assets))
    log_S[:, 0, :] = np.log(S0_arr)

    drift = (r - 0.5 * sigma_arr**2) * dt
    diffusion = sigma_arr * np.sqrt(dt)

    for t in range(n_steps):
        log_S[:, t + 1, :] = log_S[:, t, :] + drift + diffusion * Z_corr[:, t, :]

    return np.exp(log_S), Z_corr


def basket_value(S, weights):
    """Compute basket value: weighted sum of asset prices."""
    w = np.array(weights)
    return S @ w


def longstaff_schwartz_basket(paths, weights, K, r, T, poly_degree=3):
    """
    Longstaff-Schwartz for multi-asset American put on a basket.

    Parameters
    ----------
    paths : ndarray, shape (n_paths, n_steps+1, n_assets)
    weights : array-like, basket weights summing to 1.
    K : float
        Strike.
    r : float
        Risk-free rate.
    T : float
        Time to maturity.
    poly_degree : int
        Polynomial degree for LS regression.

    Returns
    -------
    price, se, exercise_times
    """
    n_paths, n_cols, n_assets = paths.shape
    n_steps = n_cols - 1
    dt = T / n_steps
    w = np.array(weights)

    # Compute basket values at each time step
    basket = np.zeros((n_paths, n_cols))
    for t in range(n_cols):
        basket[:, t] = paths[:, t, :] @ w

    cashflows = np.zeros(n_paths)
    stop_time = np.full(n_paths, n_steps, dtype=int)

    # At maturity
    cashflows[:] = np.maximum(K - basket[:, -1], 0.0)

    # Backward induction
    for t in range(n_steps - 1, 0, -1):
        B_t = basket[:, t]
        intrinsic = np.maximum(K - B_t, 0.0)

        itm = intrinsic > 0
        if itm.sum() < 2 * poly_degree * n_assets + 1:
            continue

        disc_cf = cashflows[itm] * np.exp(-r * dt * (stop_time[itm] - t))

        # Build regression features: polynomial of individual asset prices
        # Use basket value and individual asset prices as features
        S_itm = paths[:, t, :][itm]  # (n_itm, n_assets)
        B_itm = B_t[itm]

        # Normalize
        B_mean, B_std = np.mean(B_itm), np.std(B_itm)
        if B_std < 1e-12:
            B_std = 1.0
        B_norm = (B_itm - B_mean) / B_std

        # Basis: 1, B, B^2, ..., B^poly_degree, plus cross terms with assets
        features = [np.ones(itm.sum())]
        for k in range(1, poly_degree + 1):
            features.append(B_norm**k)

        # Add individual asset features (normalized)
        for a in range(n_assets):
            Sa = S_itm[:, a]
            Sa_mean, Sa_std = np.mean(Sa), np.std(Sa)
            if Sa_std < 1e-12:
                Sa_std = 1.0
            Sa_norm = (Sa - Sa_mean) / Sa_std
            features.append(Sa_norm)
            features.append(Sa_norm**2)

        basis = np.column_stack(features)

        coeffs, _, _, _ = np.linalg.lstsq(basis, disc_cf, rcond=None)
        continuation_value = basis @ coeffs

        exercise = intrinsic[itm] > continuation_value
        itm_indices = np.where(itm)[0]
        exercise_indices = itm_indices[exercise]
        cashflows[exercise_indices] = intrinsic[exercise_indices]
        stop_time[exercise_indices] = t

    discounted = cashflows * np.exp(-r * dt * stop_time)
    price = np.mean(discounted)
    se = np.std(discounted) / np.sqrt(n_paths)

    return price, se, stop_time


def pathwise_greeks_basket(paths, Z_corr, weights, K, r, T, sigma_vec, S0_vec,
                           rho, stop_time):
    """
    Compute pathwise Greeks (Delta and Vega for each asset) for the basket
    American put, using a frozen exercise boundary approach.

    The exercise boundary (stop_time) is fixed from the LS regression.
    Pathwise sensitivities are computed through the GBM dynamics.

    Parameters
    ----------
    paths : ndarray, shape (n_paths, n_steps+1, n_assets)
    Z_corr : ndarray, shape (n_paths, n_steps, n_assets)
        Correlated Brownian increments.
    weights : array-like
    K, r, T : float
    sigma_vec, S0_vec : array-like
    rho : float
    stop_time : ndarray, shape (n_paths,)
        Exercise time for each path from LS.

    Returns
    -------
    deltas : ndarray, shape (n_assets,)
        dPrice/dS0_i for each asset.
    vegas : ndarray, shape (n_assets,)
        dPrice/dsigma_i for each asset.
    """
    n_paths, n_cols, n_assets = paths.shape
    n_steps = n_cols - 1
    dt = T / n_steps
    w = np.array(weights)
    sigma_arr = np.array(sigma_vec)
    S0_arr = np.array(S0_vec)

    # For each path, the payoff at its exercise time is:
    #   payoff = max(K - sum_i w_i * S_i(tau), 0)
    # discounted by exp(-r * tau * dt)
    #
    # dS_i(t) / dS0_j = delta_{ij} * S_i(t) / S0_j  (pathwise through GBM)
    #
    # For Delta_j = d(discounted payoff) / dS0_j:
    #   = exp(-r*tau*dt) * d/dS0_j [max(K - sum_i w_i S_i(tau), 0)]
    #   = exp(-r*tau*dt) * (-w_j) * S_j(tau)/S0_j   if in the money at tau
    #
    # For Vega_j = d(discounted payoff) / dsigma_j:
    #   dS_i(t)/dsigma_j = delta_{ij} * S_i(t) * (-sigma_j * t + sqrt(dt) * sum_s Z_corr[s,j] * L[j,j]^{-1}...)
    #   More carefully:
    #   log S_i(t) = log S0_i + (r - 0.5*sigma_i^2)*t + sigma_i * sum_{s=0}^{t/dt-1} sqrt(dt)*Z_corr[s,i]
    #   d(log S_i(t))/d(sigma_j) = delta_{ij} * (-sigma_i * t + sum_{s=0}^{t/dt-1} sqrt(dt)*Z_corr[s,i])
    #   dS_i(t)/d(sigma_j) = delta_{ij} * S_i(t) * (-sigma_i * t + BM_i(t))
    #   where BM_i(t) = sum_{s=0}^{t/dt-1} sqrt(dt)*Z_corr[s,i]

    deltas = np.zeros(n_assets)
    vegas = np.zeros(n_assets)

    for j in range(n_assets):
        delta_sum = 0.0
        vega_sum = 0.0

        for p_idx in range(n_paths):
            tau = stop_time[p_idx]
            if tau == 0:
                continue

            # Basket value at exercise time
            S_tau = paths[p_idx, tau, :]
            basket_tau = np.dot(w, S_tau)
            intrinsic = K - basket_tau

            if intrinsic <= 0:
                continue

            discount = np.exp(-r * dt * tau)

            # Delta_j: pathwise derivative of payoff w.r.t. S0_j
            # d(payoff)/dS0_j = -w_j * S_j(tau) / S0_j (since payoff = K - basket)
            dPayoff_dS0j = -w[j] * S_tau[j] / S0_arr[j]
            delta_sum += discount * dPayoff_dS0j

            # Vega_j: pathwise derivative of payoff w.r.t. sigma_j
            # d(log S_j(tau))/d(sigma_j) = -sigma_j * tau*dt + sum sqrt(dt)*Z_corr[s,j]
            # But tau is in steps, so actual time = tau*dt
            actual_time = tau * dt
            bm_j = np.sum(np.sqrt(dt) * Z_corr[p_idx, :tau, j])
            dlogSj_dsigmaj = -sigma_arr[j] * actual_time + bm_j
            dSj_dsigmaj = S_tau[j] * dlogSj_dsigmaj
            dPayoff_dsigmaj = -w[j] * dSj_dsigmaj
            vega_sum += discount * dPayoff_dsigmaj

        deltas[j] = delta_sum / n_paths
        vegas[j] = vega_sum / n_paths

    return deltas, vegas


def pathwise_greeks_basket_vectorized(paths, Z_corr, weights, K, r, T, sigma_vec,
                                       S0_vec, rho, stop_time):
    """
    Vectorized version of pathwise Greeks computation.
    Frozen exercise boundary from LS.
    """
    n_paths, n_cols, n_assets = paths.shape
    n_steps = n_cols - 1
    dt = T / n_steps
    w = np.array(weights)
    sigma_arr = np.array(sigma_vec)
    S0_arr = np.array(S0_vec)

    # Gather S at exercise time for each path
    S_tau = np.zeros((n_paths, n_assets))
    for p in range(n_paths):
        S_tau[p, :] = paths[p, stop_time[p], :]

    basket_tau = S_tau @ w
    intrinsic = K - basket_tau
    itm = intrinsic > 0

    discount = np.exp(-r * dt * stop_time)

    # Deltas
    deltas = np.zeros(n_assets)
    for j in range(n_assets):
        dPayoff_dS0j = np.where(itm, -w[j] * S_tau[:, j] / S0_arr[j], 0.0)
        deltas[j] = np.mean(discount * dPayoff_dS0j)

    # Vegas
    vegas = np.zeros(n_assets)
    # Cumulative BM at exercise time for each asset
    cum_Z = np.cumsum(np.sqrt(dt) * Z_corr, axis=1)  # (n_paths, n_steps, n_assets)
    # Prepend zeros for time 0
    cum_Z_full = np.zeros((n_paths, n_steps + 1, n_assets))
    cum_Z_full[:, 1:, :] = cum_Z

    for j in range(n_assets):
        bm_j = np.zeros(n_paths)
        for p in range(n_paths):
            if stop_time[p] > 0:
                bm_j[p] = cum_Z_full[p, stop_time[p], j]

        actual_time = stop_time * dt
        dlogSj = -sigma_arr[j] * actual_time + bm_j
        dSj = S_tau[:, j] * dlogSj
        dPayoff = np.where(itm, -w[j] * dSj, 0.0)
        vegas[j] = np.mean(discount * dPayoff)

    return deltas, vegas


def run_tier3():
    """Tier 3: 5-asset basket American put with Greeks."""
    n_assets = 5
    S0_vec = [100.0, 100.0, 100.0, 100.0, 100.0]
    sigma_vec = [0.18, 0.22, 0.25, 0.20, 0.28]
    weights = [0.25, 0.20, 0.20, 0.15, 0.20]
    K = 95.0
    r = 0.05
    T = 1.0
    rho = 0.3
    n_paths = 200_000
    n_steps = 100
    seed = 77777
    poly_degree = 3

    t0 = time.time()

    # Simulate correlated paths
    print("Tier 3  Simulating correlated GBM paths...")
    paths, Z_corr = simulate_correlated_gbm(S0_vec, r, sigma_vec, T,
                                             n_steps, n_paths, rho, seed)
    EVIDENCE["tier3_correlated_normal_means"] = [float(x) for x in np.mean(Z_corr, axis=(0, 1))]
    EVIDENCE["tier3_correlated_normal_stds"] = [float(x) for x in np.std(Z_corr, axis=(0, 1))]
    EVIDENCE["tier3_correlated_normal_correlation"] = [
        float(x) for x in np.corrcoef(Z_corr.reshape(-1, n_assets), rowvar=False).ravel()
    ]

    # Longstaff-Schwartz for basket
    print("Tier 3  Running Longstaff-Schwartz...")
    am_price, am_se, stop_time = longstaff_schwartz_basket(
        paths, weights, K, r, T, poly_degree)
    EVIDENCE["tier3_stop_time_histogram"] = [
        float(x) for x in np.bincount(stop_time, minlength=n_steps + 1) / n_paths
    ]

    # European basket put from same paths
    w = np.array(weights)
    basket_T = paths[:, -1, :] @ w
    EVIDENCE["tier3_terminal_basket_summary"] = summary(basket_T)
    euro_payoff = np.maximum(K - basket_T, 0.0)
    euro_mc = np.exp(-r * T) * np.mean(euro_payoff)
    early_ex_premium = am_price - euro_mc

    # Greeks via pathwise method (vectorized)
    print("Tier 3  Computing pathwise Greeks...")
    deltas, vegas = pathwise_greeks_basket_vectorized(
        paths, Z_corr, weights, K, r, T, sigma_vec, S0_vec, rho, stop_time)

    elapsed = time.time() - t0

    # Delta-gamma parity check:
    # For a basket, sum of (w_i * S0_i * Delta_i) should be roughly -price
    # (first-order approximation for deep-enough options)
    weighted_delta = sum(weights[i] * S0_vec[i] * deltas[i] for i in range(n_assets))

    results = {
        "n_assets": n_assets,
        "S0": S0_vec,
        "sigma": sigma_vec,
        "weights": weights,
        "K": K,
        "r": r,
        "T": T,
        "rho": rho,
        "n_paths": n_paths,
        "n_steps": n_steps,
        "poly_degree": poly_degree,
        "american_basket_put_price": float(am_price),
        "american_basket_put_se": float(am_se),
        "european_basket_put_mc": float(euro_mc),
        "early_exercise_premium": float(early_ex_premium),
        "deltas": [float(d) for d in deltas],
        "vegas": [float(v) for v in vegas],
        "weighted_delta_sum": float(weighted_delta),
        "wall_time_seconds": float(elapsed),
    }

    print(f"Tier 3  American basket put = {am_price:.4f} +/- {am_se:.4f}")
    print(f"Tier 3  European basket MC  = {euro_mc:.4f}")
    print(f"Tier 3  Early-exercise prem = {early_ex_premium:.4f}")
    print(f"Tier 3  Deltas = {[f'{d:.6f}' for d in deltas]}")
    print(f"Tier 3  Vegas  = {[f'{v:.6f}' for v in vegas]}")
    print(f"Tier 3  wall time = {elapsed:.1f}s")

    return results


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    output_dir = Path(__file__).parent
    all_results = {}

    print("=" * 60)
    print("TIER 1: European Put -- Black-Scholes validation")
    print("=" * 60)
    t1 = run_tier1()
    all_results["tier1"] = t1
    print()

    print("=" * 60)
    print("TIER 2: American Put -- Longstaff-Schwartz")
    print("=" * 60)
    t2_results, t2_boundary = run_tier2()
    all_results["tier2"] = t2_results
    print()

    print("=" * 60)
    print("TIER 3: 5-Asset Basket American Put + Greeks")
    print("=" * 60)
    t3 = run_tier3()
    all_results["tier3"] = t3
    print()

    # Save results
    results_path = output_dir / "results.json"
    with open(results_path, "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"Results saved to {results_path}")

    # Save exercise boundary for Tier 2
    np.save(output_dir / "exercise_boundary_tier2.npy", t2_boundary)
    with open(output_dir / "computation_evidence.json", "w") as f:
        json.dump(EVIDENCE, f, indent=2, sort_keys=True)

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Tier 1: BS = {t1['bs_price']:.6f}, MC = {t1['mc_price']:.6f}")
    print(f"Tier 2: BS Euro = {t2_results['bs_european_put']:.4f}, "
          f"American = {t2_results['american_put_price']:.4f}, "
          f"Premium = {t2_results['early_exercise_premium']:.4f}")
    print(f"Tier 3: Basket American = {t3['american_basket_put_price']:.4f} "
          f"+/- {t3['american_basket_put_se']:.4f}")


if __name__ == "__main__":
    main()
