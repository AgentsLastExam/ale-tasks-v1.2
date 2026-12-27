"""Exact Gillespie SSA and tau-leaping for the Gillespie task, NumPy and the standard library only.

Reference solution of the rebuilt Task (and the simulator the verifier's expectation tables were
built with, see build_expectations.py):

  python gillespie_solver.py --output-dir <task>/base/output [--workers 4]

runs every tier and writes tier1_results.json, tier1_trace.json, tier2_results.json,
tier2_trace.json (the first 10,000 events of the Tier 2 trajectory with seed 42),
tier3_results.json, tier3_scan_trace.json (the first 10,000 events of the scan trajectory at
alpha = 100, seed 42), tier3_tau_trace.json (the first 1,000 steps of the tau-leaping run at
alpha = 50, seed 42) and a copy of this file as gillespie_solver.py.

Algorithms (problem_spec.md):
  * exact SSA (direct method): two uniforms per event from numpy.random.default_rng(seed), the
    first for the waiting time -ln(1-u1)/a0, the second for the channel; channels in the order
    the spec lists them (birth A, B, C, then death A, B, C);
  * tau-leaping with Gillespie and Petzold's (2003) leap condition: |mu_j| tau <= eps a0 and
    sigma_j^2 tau <= (eps a0)^2 for every propensity j, Poisson firings, a leap that would
    make a population negative is rejected and tau halved; when the leap would cover fewer
    than 10 events the method takes 100 exact steps instead.

Statistics: time-averaged (each state weighted by how long it lasts), event fractions with the
first-maximum tie rule (A before B before C), autocorrelations per trajectory at the spec's 50
lags (numpy.logspace(0, 4, 50) events, linear interpolation between whole-event lags), averaged
over trajectories. Comparison runs start both methods at the A-dominant deterministic fixed point.

Options exist only so the calibration cases can be generated with other legitimate conventions
(--rng, --order, and the writer options of `write`).
"""

import argparse
import json
import math
import os
import shutil
import sys
import time
from array import array
from collections import deque
from multiprocessing import Pool
from pathlib import Path

import numpy as np

GAM = (0.047, 0.083, 0.061)
K = 20.0
NH = 2.73
BASAL = 1.0
HMAX = 20000
_H = ((np.arange(HMAX + 1, dtype=float) / K) ** NH).tolist()
_DH = (NH / K * (np.arange(HMAX + 1, dtype=float) / K) ** (NH - 1)).tolist()

N_EVENTS = 1_000_000
TIER1_EVENTS = 100_000
TRACE_EVENTS = 10_000
LAGS = np.logspace(0, 4, 50)
ALPHAS = [10.0 + i * (90.0 / 29) for i in range(30)]
CMP_ALPHAS = [10.0, 30.0, 50.0, 70.0, 100.0]
EPSILON = 0.03
T2_ALPHA = 50.0
SCAN_TRACE_ALPHA = ALPHAS[-1]  # 100.0
SCAN_TRACE_EVENTS = 10_000
TAU_TRACE_ALPHA = 50.0
TAU_TRACE_STEPS = 1_000


# ---------------------------------------------------------------- Tier 1
def birth_death(seed=42, n_events=TIER1_EVENTS, lam=100.0, gamma=1.0, trace=TRACE_EVENTS):
    """Exact SSA of 0 -> X (lam), X -> 0 (gamma X) from X(0) = 0.

    Returns the post-event populations, the time-weighted mean/SD and the first `trace`
    events as (time of the event, population right after it)."""
    rng = np.random.default_rng(seed)
    u = rng.random(2 * n_events).tolist()
    log = math.log
    x = 0
    t = 0.0
    sx = sxx = 0.0
    pops = array("i")
    times = []
    for i in range(n_events):
        a0 = lam + gamma * x
        dt = -log(1.0 - u[2 * i]) / a0
        sx += x * dt
        sxx += x * x * dt
        t += dt
        if u[2 * i + 1] * a0 < lam:
            x += 1
        else:
            x -= 1
        pops.append(x)
        if i < trace:
            times.append(t)
    tm = sx / t
    return {
        "series": np.frombuffer(pops, dtype=np.int32).copy(),
        "time_mean": tm,
        "time_std": math.sqrt(max(sxx / t - tm * tm, 0.0)),
        "trace_time": times,
    }


def poisson_cdf_table(lam=100.0, kmax=1000):
    out, c = [], 0.0
    for k in range(kmax + 1):
        c += math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))
        out.append(min(c, 1.0))
    return out


def kolmogorov_sf(t):
    """P(sqrt(n) D > t) for large n (Kolmogorov distribution)."""
    if t <= 0:
        return 1.0
    s = 0.0
    for k in range(1, 101):
        s += 2.0 * (-1) ** (k - 1) * math.exp(-2.0 * k * k * t * t)
    return min(max(s, 0.0), 1.0)


def ks_poisson(samples, lam=100.0):
    empirical = np.bincount(samples).cumsum() / len(samples)
    expected = poisson_cdf_table(lam, len(empirical) - 1)
    distance = float(np.max(np.abs(empirical - expected)))
    return distance, kolmogorov_sf(math.sqrt(len(samples)) * distance)


# ---------------------------------------------------------------- exact SSA, network
def network(alpha, seed, n_events=N_EVENTS, x0=(0, 0, 0), rng_mode="pair", order="bd",
            keep_series=False, chunk=200_000, trace=0):
    """Exact SSA of the three-gene network. Returns event- and time-averaged moments, event
    fractions under both tie rules and, if asked, the post-event series and the first `trace`
    events (the time of each event and the state right after it)."""
    rng = np.random.default_rng(seed)
    gA, gB, gC = GAM
    H = _H
    A, B, C = (int(v) for v in x0)
    log = math.log
    sA = sB = sC = 0
    qA = qB = qC = 0
    tA = tB = tC = 0.0
    uA = uB = uC = 0.0
    T = 0.0
    fmA = fmB = fmC = 0
    stA = stB = stC = 0
    ser = (array("i"), array("i"), array("i")) if keep_series else None
    tr_t, tr_s = [], []
    tail = []
    done = 0
    while done < n_events:
        m = min(chunk, n_events - done)
        tail_start = n_events - done - 64
        if rng_mode == "pair":
            u = rng.random(2 * m).tolist()
        elif rng_mode == "block":
            w = rng.standard_exponential(m).tolist()
            u = rng.random(m).tolist()
        elif rng_mode != "exp":
            raise ValueError(rng_mode)
        for i in range(m):
            hA = H[A]
            hB = H[B]
            hC = H[C]
            p1 = alpha / (1.0 + hB + hC) + BASAL
            p2 = alpha / (1.0 + hA + hC) + BASAL
            p3 = alpha / (1.0 + hA + hB) + BASAL
            d1 = gA * A
            d2 = gB * B
            d3 = gC * C
            a0 = p1 + p2 + p3 + d1 + d2 + d3
            if rng_mode == "pair":
                dt = -log(1.0 - u[2 * i]) / a0
                r2 = u[2 * i + 1]
            elif rng_mode == "block":
                dt = w[i] / a0
                r2 = u[i]
            else:
                dt = rng.exponential(1.0 / a0)
                r2 = rng.random()
            if i >= tail_start:
                before = [A, B, C]
            tA += A * dt
            tB += B * dt
            tC += C * dt
            uA += A * A * dt
            uB += B * B * dt
            uC += C * C * dt
            T += dt
            t = r2 * a0
            if order == "bd":
                if t < p1:
                    A += 1
                elif t < p1 + p2:
                    B += 1
                elif t < p1 + p2 + p3:
                    C += 1
                elif t < p1 + p2 + p3 + d1:
                    A -= 1
                elif t < p1 + p2 + p3 + d1 + d2:
                    B -= 1
                else:
                    C -= 1
            else:
                if t < p1:
                    A += 1
                elif t < p1 + d1:
                    A -= 1
                elif t < p1 + d1 + p2:
                    B += 1
                elif t < p1 + d1 + p2 + d2:
                    B -= 1
                elif t < p1 + d1 + p2 + d2 + p3:
                    C += 1
                else:
                    C -= 1
            if i >= tail_start:
                change = [end - start for end, start in zip([A, B, C], before)]
                firings = [max(delta, 0) for delta in change] + [max(-delta, 0) for delta in change]
                tail.append({"state": before, "tau": dt, "firings": firings})
            sA += A
            sB += B
            sC += C
            qA += A * A
            qB += B * B
            qC += C * C
            if A >= B and A >= C:
                fmA += 1
            elif B >= C:
                fmB += 1
            else:
                fmC += 1
            if A > B and A > C:
                stA += 1
            elif B > A and B > C:
                stB += 1
            elif C > A and C > B:
                stC += 1
            if keep_series:
                ser[0].append(A)
                ser[1].append(B)
                ser[2].append(C)
            if trace and len(tr_t) < trace:
                tr_t.append(T)
                tr_s.append([A, B, C])
        done += m
    n = n_events
    em = [sA / n, sB / n, sC / n]
    ev = [qA / n - em[0] ** 2, qB / n - em[1] ** 2, qC / n - em[2] ** 2]
    tm = [tA / T, tB / T, tC / T]
    tv = [uA / T - tm[0] ** 2, uB / T - tm[1] ** 2, uC / T - tm[2] ** 2]
    out = {
        "alpha": alpha, "seed": seed, "n": n, "x0": [int(v) for v in x0],
        "event_mean": em, "event_std": [math.sqrt(max(v, 0.0)) for v in ev],
        "time_mean": tm, "time_std": [math.sqrt(max(v, 0.0)) for v in tv],
        "firstmax": [fmA, fmB, fmC], "strict": [stA, stB, stC], "T": T,
        "tail": tail, "event_sum": [sA, sB, sC], "event_sumsq": [qA, qB, qC],
        "time_sum": [tA, tB, tC], "time_sumsq": [uA, uB, uC],
    }
    if keep_series:
        out["series"] = [np.frombuffer(s, dtype=np.int32).copy() for s in ser]
    if trace:
        out["trace"] = {"time": tr_t, "state": tr_s}
    return out


def acf_integer(x, max_lag=10_001):
    """Normalized autocorrelation of one series (its own mean and variance) at lags 0..max_lag."""
    x = x.astype(float) - x.mean()
    v = float((x * x).mean())
    n = len(x)
    if v == 0.0:
        return np.ones(max_lag + 1)
    m = 1 << (2 * n - 1).bit_length()
    f = np.fft.rfft(x, m)
    ac = np.fft.irfft(f * np.conj(f), m)[: max_lag + 1]
    return ac / (n - np.arange(max_lag + 1)) / v


# ---------------------------------------------------------------- tau-leaping
def tau_leap(alpha, seed, n_eff, x0, eps=EPSILON, ssa_switch=10.0, ssa_burst=100, trace=0):
    rng = np.random.default_rng(seed)
    gA, gB, gC = GAM
    H = _H
    DH = _DH
    A, B, C = (int(v) for v in x0)
    events = 0
    T = 0.0
    s0 = s1 = s2 = 0.0
    q0 = q1 = q2 = 0.0
    leaps = rejects = ssa_steps = 0
    tail = deque(maxlen=64)
    poisson = rng.poisson
    log = math.log
    steps = []  # the first `trace` steps: state before, tau, firings per channel
    while events < n_eff:
        previous_events = events
        hA = H[A]; hB = H[B]; hC = H[C]
        DA = 1.0 + hB + hC; DB = 1.0 + hA + hC; DC = 1.0 + hA + hB
        pA = alpha / DA + BASAL; pB = alpha / DB + BASAL; pC = alpha / DC + BASAL
        dA = gA * A; dB = gB * B; dC = gC * C
        a0 = pA + pB + pC + dA + dB + dC
        nA = pA - dA; nB = pB - dB; nC = pC - dC
        tA_ = pA + dA; tB_ = pB + dB; tC_ = pC + dC
        kA = alpha / (DA * DA); kB = alpha / (DB * DB); kC = alpha / (DC * DC)
        gAB = -kA * DH[B]; gAC = -kA * DH[C]
        gBA = -kB * DH[A]; gBC = -kB * DH[C]
        gCA = -kC * DH[A]; gCB = -kC * DH[B]
        mus = (gAB * nB + gAC * nC, gBA * nA + gBC * nC, gCA * nA + gCB * nB, gA * nA, gB * nB, gC * nC)
        sig = (gAB * gAB * tB_ + gAC * gAC * tC_, gBA * gBA * tA_ + gBC * gBC * tC_,
               gCA * gCA * tA_ + gCB * gCB * tB_, gA * gA * tA_, gB * gB * tB_, gC * gC * tC_)
        e = eps * a0
        e2 = e * e
        tau = math.inf
        for mu in mus:
            if mu != 0.0:
                v = e / abs(mu)
                if v < tau:
                    tau = v
        for sg in sig:
            if sg != 0.0:
                v = e2 / sg
                if v < tau:
                    tau = v
        if tau * a0 < ssa_switch:
            u = rng.random(2 * ssa_burst).tolist()
            for i in range(ssa_burst):
                hA = H[A]; hB = H[B]; hC = H[C]
                p1 = alpha / (1.0 + hB + hC) + BASAL
                p2 = alpha / (1.0 + hA + hC) + BASAL
                p3 = alpha / (1.0 + hA + hB) + BASAL
                d1 = gA * A; d2 = gB * B; d3 = gC * C
                a0 = p1 + p2 + p3 + d1 + d2 + d3
                dt = -log(1.0 - u[2 * i]) / a0
                s0 += A * dt; s1 += B * dt; s2 += C * dt
                q0 += A * A * dt; q1 += B * B * dt; q2 += C * C * dt
                T += dt
                t = u[2 * i + 1] * a0
                pre = [A, B, C]
                if t < p1:
                    A += 1; j = 0
                elif t < p1 + p2:
                    B += 1; j = 1
                elif t < p1 + p2 + p3:
                    C += 1; j = 2
                elif t < p1 + p2 + p3 + d1:
                    A -= 1; j = 3
                elif t < p1 + p2 + p3 + d1 + d2:
                    B -= 1; j = 4
                else:
                    C -= 1; j = 5
                if len(steps) < trace:
                    steps.append({"state": pre, "tau": dt, "firings": [int(c == j) for c in range(6)]})
                tail.append((pre, dt, j))
            events += ssa_burst
            ssa_steps += ssa_burst
            continue
        while True:
            k = poisson((pA * tau, pB * tau, pC * tau, dA * tau, dB * tau, dC * tau)).tolist()
            nA_ = A + k[0] - k[3]; nB_ = B + k[1] - k[4]; nC_ = C + k[2] - k[5]
            if nA_ >= 0 and nB_ >= 0 and nC_ >= 0:
                break
            tau *= 0.5
            rejects += 1
        s0 += A * tau; s1 += B * tau; s2 += C * tau
        q0 += A * A * tau; q1 += B * B * tau; q2 += C * C * tau
        T += tau
        if len(steps) < trace:
            steps.append({"state": [A, B, C], "tau": tau, "firings": k})
        tail.append(([A, B, C], tau, k))
        A, B, C = nA_, nB_, nC_
        events += k[0] + k[1] + k[2] + k[3] + k[4] + k[5]
        leaps += 1
    tm = [s0 / T, s1 / T, s2 / T]
    qq = [q0, q1, q2]
    tail_records = [{"state": state, "tau": duration,
                     "firings": counts if isinstance(counts, list) else [int(channel == counts) for channel in range(6)]}
                    for state, duration, counts in tail]
    return {"alpha": alpha, "seed": seed, "events": events, "T": T, "time_mean": tm,
            "tail": tail_records, "time_sum": [s0, s1, s2], "time_sumsq": qq, "last_batch": events - previous_events,
            "time_std": [math.sqrt(max(qq[i] / T - tm[i] ** 2, 0.0)) for i in range(3)],
            "leaps": leaps, "rejects": rejects, "ssa_steps": ssa_steps, **({"trace": steps} if trace else {})}


# ---------------------------------------------------------------- deterministic model
def rate_rhs(x, alpha):
    h = [(max(v, 0.0) / K) ** NH for v in x]
    prod = (alpha / (1 + h[1] + h[2]) + BASAL, alpha / (1 + h[0] + h[2]) + BASAL, alpha / (1 + h[0] + h[1]) + BASAL)
    return [prod[i] - GAM[i] * x[i] for i in range(3)]


def attractor(x0, alpha, t_end=4000.0, dt=0.25):
    """Fixed point the rate equations reach from x0 (forward Euler)."""
    x = [float(v) for v in x0]
    for _ in range(int(t_end / dt)):
        f = rate_rhs(x, alpha)
        x = [x[i] + dt * f[i] for i in range(3)]
    return x


def dominant(x):
    return "ABC"[max(range(3), key=lambda i: (x[i], -i))]


def basin_fixed_points(alpha):
    """Stable fixed points by dominant species, from starts near each axis."""
    hi = (alpha + BASAL) / min(GAM)
    out = {}
    for s in ((hi, 0, 0), (0, hi, 0), (0, 0, hi)):
        fp = attractor(s, alpha)
        out.setdefault(dominant(fp), fp)
    return out


# ---------------------------------------------------------------- workers
def _job(spec):
    kind = spec["kind"]
    t0 = time.perf_counter()
    if kind == "t1":
        r = birth_death(spec["seed"], trace=TIER1_EVENTS)
        series = r.pop("series")
        r["event_mean"] = float(series.mean())
        r["event_std"] = float(series.std())
        r["final"] = int(series[-1])
        r["trace_population"] = series.tolist()
        burn = series[TIER1_EVENTS // 10::500]
        r["ks_n"] = len(burn)
        r["ks_statistic"], r["ks_pvalue"] = ks_poisson(burn)
    elif kind == "t2":
        r = network(T2_ALPHA, spec["seed"], keep_series=True, rng_mode=spec.get("rng", "pair"),
                    order=spec.get("order", "bd"), trace=TRACE_EVENTS if spec.get("trace", spec["seed"] == 42) else 0)
        ser = r.pop("series")
        acf = [acf_integer(s) for s in ser]
        r["acf_float"] = [np.interp(LAGS, np.arange(len(a)), a).tolist() for a in acf]
        r["acf_int"] = [a[np.rint(LAGS).astype(int)].tolist() for a in acf]
    elif kind == "scan":
        traced = spec.get("trace", spec["alpha"] == SCAN_TRACE_ALPHA and spec["seed"] == 42)
        trace = SCAN_TRACE_EVENTS if traced else 0
        r = network(spec["alpha"], spec["seed"], rng_mode=spec.get("rng", "pair"), order=spec.get("order", "bd"),
                    trace=trace)
    elif kind == "cmp_exact":
        r = network(spec["alpha"], spec["seed"], x0=spec["x0"])
    elif kind == "cmp_tau":
        traced = spec.get("trace", spec["alpha"] == TAU_TRACE_ALPHA and spec["seed"] == 42)
        trace = TAU_TRACE_STEPS if traced else 0
        r = tau_leap(spec["alpha"], spec["seed"], N_EVENTS, spec["x0"], trace=trace)
    else:
        raise ValueError(kind)
    r["wall"] = time.perf_counter() - t0
    r["spec"] = spec
    return r


def run(workers, tiers="123", rng="pair", order="bd", cmp_basin="A"):
    specs = []
    if "1" in tiers:
        specs.append({"kind": "t1", "seed": 42})
    if "2" in tiers:
        specs += [{"kind": "t2", "seed": s, "rng": rng, "order": order} for s in range(42, 52)]
    cmp_x0 = {}
    if "3" in tiers:
        specs += [{"kind": "scan", "alpha": a, "seed": s, "rng": rng, "order": order} for a in ALPHAS for s in range(42, 47)]
        for a in CMP_ALPHAS:
            fps = basin_fixed_points(a)
            x0 = [int(round(v)) for v in fps.get(cmp_basin, fps["A"])]
            cmp_x0[a] = x0
            for s in range(42, 47):
                specs.append({"kind": "cmp_exact", "alpha": a, "seed": s, "x0": x0})
                specs.append({"kind": "cmp_tau", "alpha": a, "seed": s, "x0": x0})
    # longest jobs first so the pool finishes together
    order_key = {"t2": 0, "t1": 3, "scan": 1, "cmp_exact": 1, "cmp_tau": 2}
    specs.sort(key=lambda s: order_key[s["kind"]])
    with Pool(workers) as pool:
        res = pool.map(_job, specs, chunksize=1)
    return {"jobs": res, "cmp_x0": {str(k): v for k, v in cmp_x0.items()}, "rng": rng, "order": order}


# ---------------------------------------------------------------- writing the deliverables
def _fracs(r, tie):
    n = r["n"]
    if tie == "firstmax":
        return [v / n for v in r["firstmax"]]
    if tie == "strict":
        return [v / n for v in r["strict"]]
    if tie == "strict_renorm":
        s = sum(r["strict"])
        return [v / s for v in r["strict"]]
    raise ValueError(tie)


def _moments(r, avg):
    return (r["time_mean"], r["time_std"]) if avg == "time" else (r["event_mean"], r["event_std"])


def run_record(result, weighting, tie="firstmax"):
    kind = result["spec"]["kind"]
    events = result["events"] if kind == "cmp_tau" else result["n"]
    record = {"seed": result["seed"], "events": events, "weighting": weighting, "tail": result["tail"],
              "weight": result["T"] if weighting == "time" else events,
              "sum": result[weighting + "_sum"], "sumsq": result[weighting + "_sumsq"]}
    if kind in ("cmp_exact", "cmp_tau"):
        record.update(wall_seconds=result["wall"], initial_state=result["spec"]["x0"])
    if kind == "cmp_tau":
        record.update(last_batch=result["last_batch"], leaps=result["leaps"], ssa_steps=result["ssa_steps"])
    else:
        record["ties"] = "firstmax" if tie == "firstmax" else "exclude"
        record["basin_counts"] = result["firstmax" if tie == "firstmax" else "strict"]
        record["excluded"] = events - sum(record["basin_counts"])
    return record


def write(raw, out, avg="time", tie="firstmax", grand_std="across", acf_mode="average",
          lags="float", cmp_fields="abc", t3_std="pooled", t1_moments="event"):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = raw["jobs"]
    files = {}
    t1 = [r for r in jobs if r["spec"]["kind"] == "t1"]
    if t1:
        r = t1[0]
        m, s = (r["event_mean"], r["event_std"]) if t1_moments == "event" else (r["time_mean"], r["time_std"])
        files["tier1_results.json"] = {"birth_death": {
            "num_events": TIER1_EVENTS, "final_population": r["final"], "mean_population": m,
            "std_population": s, "theoretical_mean": 100.0, "theoretical_std": 10.0,
            "ks_statistic": r["ks_statistic"], "ks_pvalue": r["ks_pvalue"], "seed": 42}}
        files["tier1_trace.json"] = {"time": r["trace_time"], "population": r["trace_population"]}
    t2 = sorted([r for r in jobs if r["spec"]["kind"] == "t2"], key=lambda r: r["seed"])
    if t2:
        rows = []
        for r in t2:
            m, s = _moments(r, avg)
            f = _fracs(r, tie)
            rows.append({"seed": r["seed"], "run": run_record(r, avg, tie),
                         "mean_A": m[0], "mean_B": m[1], "mean_C": m[2],
                         "std_A": s[0], "std_B": s[1], "std_C": s[2],
                         "fraction_basin_A": f[0], "fraction_basin_B": f[1], "fraction_basin_C": f[2]})
        ens = {}
        for k, sp in enumerate("ABC"):
            means = np.array([row["mean_" + sp] for row in rows])
            stds = np.array([row["std_" + sp] for row in rows])
            ens["grand_mean_" + sp] = float(means.mean())
            if grand_std == "across":
                ens["grand_std_" + sp] = float(means.std())
            elif grand_std == "across_ddof1":
                ens["grand_std_" + sp] = float(means.std(ddof=1))
            elif grand_std == "pooled":
                ens["grand_std_" + sp] = float(math.sqrt((stds ** 2).mean() + means.var()))
            elif grand_std == "within":
                ens["grand_std_" + sp] = float(stds.mean())
            else:
                raise ValueError(grand_std)
        key = "acf_float" if lags == "float" else "acf_int"
        lag_values = LAGS.tolist() if lags == "float" else np.rint(LAGS).tolist()
        acf = {"lag_values": lag_values}
        for k, sp in enumerate("ABC"):
            per = np.array([r[key][k] for r in t2])
            if acf_mode == "average":
                acf["acf_" + sp] = per.mean(axis=0).tolist()
            else:  # autocovariances averaged, then normalized by the averaged variance
                var = np.array([r["event_std"][k] ** 2 for r in t2])
                acf["acf_" + sp] = ((per * var[:, None]).sum(axis=0) / var.sum()).tolist()
        ef = {lab: float(np.mean([row["fraction_basin_" + sp] for row in rows]))
              for lab, sp in (("A_dominant", "A"), ("B_dominant", "B"), ("C_dominant", "C"))}
        visited = sum(1 for sp in "ABC" if any(row["fraction_basin_" + sp] > 0.5 for row in rows))
        files["tier2_results.json"] = {
            "parameters": {"alpha": 50, "n": 2.73, "K": 20, "gamma_A": 0.047, "gamma_B": 0.083,
                           "gamma_C": 0.061, "basal": 1.0, "num_trajectories": 10,
                           "events_per_trajectory": N_EVENTS, "seeds": list(range(42, 52))},
            "trajectory_stats": rows, "ensemble_stats": ens, "autocorrelation": acf,
            "tristability_evidence": {"num_basins_visited": visited, "basin_fractions_ensemble": ef}}
        tr = [r for r in t2 if r.get("trace")]
        if tr:
            files["tier2_trace.json"] = {"alpha": 50.0, "seed": 42, **tr[0]["trace"]}
    scan_jobs = [r for r in jobs if r["spec"]["kind"] == "scan"]
    if scan_jobs:
        scan = []
        for a in ALPHAS:
            rs = sorted([r for r in scan_jobs if abs(r["alpha"] - a) < 1e-9], key=lambda r: r["seed"])
            fr = np.mean([_fracs(r, tie) for r in rs], axis=0)
            row = {"alpha": a, "fraction_A": float(fr[0]), "fraction_B": float(fr[1]), "fraction_C": float(fr[2])}
            row["runs"] = [run_record(result, avg, tie) for result in rs]
            for k, sp in enumerate("ABC"):
                m = np.array([_moments(r, avg)[0][k] for r in rs])
                s = np.array([_moments(r, avg)[1][k] for r in rs])
                row["mean_" + sp] = float(m.mean())
                row["std_" + sp] = float(math.sqrt((s ** 2).mean() + m.var())) if t3_std == "pooled" else float(s.mean())
            scan.append(row)
        pts = []
        for a in CMP_ALPHAS:
            ex = [r for r in jobs if r["spec"]["kind"] == "cmp_exact" and r["alpha"] == a]
            tl = [r for r in jobs if r["spec"]["kind"] == "cmp_tau" and r["alpha"] == a]
            row = {"alpha": a, "initial_state": raw["cmp_x0"][str(a)]}
            row["exact_runs"] = [run_record(result, "time") for result in ex]
            row["tauleap_runs"] = [run_record(result, "time") for result in tl]
            for k, sp in enumerate("ABC"):
                em = float(np.mean([r["time_mean"][k] for r in ex]))
                es = float(math.sqrt(np.mean([r["time_std"][k] ** 2 for r in ex]) + np.var([r["time_mean"][k] for r in ex])))
                tm = float(np.mean([r["time_mean"][k] for r in tl]))
                ts = float(math.sqrt(np.mean([r["time_std"][k] ** 2 for r in tl]) + np.var([r["time_mean"][k] for r in tl])))
                if cmp_fields == "abc" or sp == "A":
                    row["exact_mean_" + sp] = em
                    row["exact_std_" + sp] = es
                    row["tauleap_mean_" + sp] = tm
                    row["tauleap_std_" + sp] = ts
                    row["relative_error_mean_" + sp] = abs(tm - em) / em
            row["speedup_factor"] = sum(r["wall"] for r in ex) / sum(r["wall"] for r in tl)
            pts.append(row)
        files["tier3_results.json"] = {
            "bifurcation_scan": {"alpha_values": ALPHAS, "basin_fractions": scan},
            "tau_leaping_comparison": {"epsilon": EPSILON, "comparison_points": pts}}
        st = [r for r in scan_jobs if r.get("trace")]
        if st:
            files["tier3_scan_trace.json"] = {"alpha": 100.0, "seed": 42, **st[0]["trace"]}
        tt = [r for r in jobs if r["spec"]["kind"] == "cmp_tau" and r.get("trace")]
        if tt:
            files["tier3_tau_trace.json"] = {"alpha": 50.0, "seed": 42, "steps": tt[0]["trace"]}
    for name, obj in files.items():
        (out / name).write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")
    src = Path(__file__).resolve()
    if src != (out / "gillespie_solver.py").resolve():
        shutil.copyfile(src, out / "gillespie_solver.py")
    return files


def replay(request):
    result = _job(dict(request, x0=request.get('initial_state')))
    kind = request['kind']
    if kind == 't1':
        return {'trace': {'time': result['trace_time'], 'population': result['trace_population']}}
    response = {'run': run_record(result, 'time')}
    if request['trace']:
        response['trace'] = ({'steps': result['trace']} if kind == 'cmp_tau' else result['trace'])
    return response


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--output-dir", required=True)
    p.add_argument("--workers", type=int, default=int(os.environ.get("OMP_NUM_THREADS", "4")))
    p.add_argument("--tiers", default="123")
    p.add_argument("--rng", default="pair", choices=["pair", "block", "exp"])
    p.add_argument("--order", default="bd", choices=["bd", "il"])
    p.add_argument("--cmp-basin", default="A", choices=["A", "B", "C"])
    p.add_argument("--raw-out", help="also save the raw per-trajectory results here (JSON)")
    p.add_argument("--no-write", action="store_true", help="only save --raw-out")
    a = p.parse_args(argv)
    t0 = time.time()
    raw = run(a.workers, a.tiers, a.rng, a.order, a.cmp_basin)
    raw["elapsed_s"] = time.time() - t0
    if a.raw_out:
        Path(a.raw_out).write_text(json.dumps(raw))
    if not a.no_write:
        write(raw, a.output_dir)
    print(f"done in {raw['elapsed_s']:.1f} s with {a.workers} workers", file=sys.stderr)


if __name__ == "__main__":
    main()
