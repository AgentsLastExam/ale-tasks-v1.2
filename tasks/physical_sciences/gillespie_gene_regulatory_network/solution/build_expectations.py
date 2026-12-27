"""Build the verifier's expectation tables (tests/assets/expectations.json) with gillespie_solver.py.

Run once at build time, in the Task image (NumPy 2.4.4):

  python build_expectations.py --out expectations.json --raw trajectories.json --workers 20

(--from-raw rebuilds the tables from trajectories.json without simulating.)

The model is fully specified, so what an honest 10^6-event trajectory reports is known in
advance, given the basins it spends its events in:

* zero-start tables, for every alpha of the Tier 3 grid and alpha = 30, 50, 70: trajectories from
  A = B = C = 0 (seeds 100000 + k) are screened for 60,000 events to see which basin each one
  enters, and up to FULL entering each basin are run for 10^6 events. Every event is filed under
  the basin its state is in (first-maximum rule), and per basin the tables hold the event count,
  the first and second moments of A, B and C over those events (event-weighted, and time-weighted
  with each state weighted by its waiting time) and the mean waiting time per event. A row of an
  agent's output with event fractions f_b then has the expected moments of the mixture of these
  basin distributions (time weights f_b tau_b for the time-averaged convention). Only
  trajectories that spend at least 2% of their events in a basin feed its moments: the few events
  of the zero start's transient that briefly have another species on top are not visits;
* fixed-point tables, for the five comparison alphas: the same from each basin's deterministic
  fixed point (rounded), where the comparison runs start;
* per basin, the mean and spread of the per-trajectory statistics of the trajectories that stay
  in it (>= 99.5% of their events; the rest is the start's transient), which is what a Tier 2 or
  Tier 3 trajectory in that basin reports, and which sets the scorer's tolerances;
* at alpha = 50, each basin's mean per-trajectory autocorrelation at lags 0..10000 events;
* Tier 1: the birth-death summaries of many seeds (all events, after a 10% burn-in, and time
  averaged) and the KS statistic and p-value of 180 thinned samples.

Seeds never overlap the Task's seeds (42-51), so no table is a copy of an agent's result.
"""

import argparse
import json
import math
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gillespie_solver as gs  # noqa: E402

SCREEN_EVENTS = 60_000
PURE = 0.995
VISIT = 0.02


def network_by_basin(alpha, seed, n_events=gs.N_EVENTS, x0=(0, 0, 0), keep_series=False):
    """gillespie_solver.network's exact SSA (same draws), with moments filed by basin."""
    rng = np.random.default_rng(seed)
    gA, gB, gC = gs.GAM
    H = gs._H
    BASAL = gs.BASAL
    log = math.log
    A, B, C = (int(v) for v in x0)
    cnt = [0, 0, 0]
    e1 = [[0.0] * 3 for _ in range(3)]
    e2 = [[0.0] * 3 for _ in range(3)]
    tt = [0.0, 0.0, 0.0]
    tn = [0, 0, 0]
    t1 = [[0.0] * 3 for _ in range(3)]
    t2 = [[0.0] * 3 for _ in range(3)]
    ser = ([], [], []) if keep_series else None
    b = 0 if (A >= B and A >= C) else (1 if B >= C else 2)
    done = 0
    while done < n_events:
        m = min(200_000, n_events - done)
        u = rng.random(2 * m).tolist()
        for i in range(m):
            hA = H[A]; hB = H[B]; hC = H[C]
            p1 = alpha / (1.0 + hB + hC) + BASAL
            p2 = alpha / (1.0 + hA + hC) + BASAL
            p3 = alpha / (1.0 + hA + hB) + BASAL
            d1 = gA * A; d2 = gB * B; d3 = gC * C
            a0 = p1 + p2 + p3 + d1 + d2 + d3
            dt = -log(1.0 - u[2 * i]) / a0
            tb = t1[b]; qb = t2[b]
            tb[0] += A * dt; tb[1] += B * dt; tb[2] += C * dt
            qb[0] += A * A * dt; qb[1] += B * B * dt; qb[2] += C * C * dt
            tt[b] += dt
            tn[b] += 1
            t = u[2 * i + 1] * a0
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
            b = 0 if (A >= B and A >= C) else (1 if B >= C else 2)
            cnt[b] += 1
            eb = e1[b]; sb = e2[b]
            eb[0] += A; eb[1] += B; eb[2] += C
            sb[0] += A * A; sb[1] += B * B; sb[2] += C * C
            if keep_series:
                ser[0].append(A); ser[1].append(B); ser[2].append(C)
        done += m
    n = n_events
    tot_e1 = [sum(e1[k][s] for k in range(3)) for s in range(3)]
    tot_e2 = [sum(e2[k][s] for k in range(3)) for s in range(3)]
    tot_t = sum(tt)
    tot_t1 = [sum(t1[k][s] for k in range(3)) for s in range(3)]
    tot_t2 = [sum(t2[k][s] for k in range(3)) for s in range(3)]
    em = [v / n for v in tot_e1]
    tm = [v / tot_t for v in tot_t1]
    out = {"alpha": alpha, "seed": seed, "x0": list(x0), "cnt": cnt, "e1": e1, "e2": e2, "tt": tt, "tn": tn,
           "t1": t1, "t2": t2,
           "event_mean": em, "event_std": [math.sqrt(max(tot_e2[s] / n - em[s] ** 2, 0)) for s in range(3)],
           "time_mean": tm, "time_std": [math.sqrt(max(tot_t2[s] / tot_t - tm[s] ** 2, 0)) for s in range(3)]}
    i = max(range(3), key=lambda k: cnt[k])
    out["basin"], out["purity"] = "ABC"[i], cnt[i] / n
    if keep_series:
        out["series"] = [np.array(s, dtype=np.int32) for s in ser]
    return out


def screen(arg):
    alpha, seed = arg
    r = gs.network(alpha, seed, SCREEN_EVENTS)
    f = r["firstmax"]
    return alpha, seed, "ABC"[max(range(3), key=lambda k: f[k])]


def full(arg):
    alpha, seed, x0, want_acf = arg
    r = network_by_basin(alpha, seed, x0=x0, keep_series=want_acf)
    if want_acf:
        acf = [gs.acf_integer(s) for s in r.pop("series")]
        r["acf"] = [a.tolist() for a in acf]
        r["acf_lags"] = [np.interp(gs.LAGS, np.arange(len(a)), a).tolist() for a in acf]
    return r


def tier1(seed):
    r = gs.birth_death(seed)
    x = r["series"]
    d, p = gs.ks_poisson(x[10000::500])
    return {"seed": seed, "event_mean": float(x.mean()), "event_std": float(x.std()),
            "burn_mean": float(x[10000:].mean()), "burn_std": float(x[10000:].std()),
            "time_mean": r["time_mean"], "time_std": r["time_std"], "final": int(x[-1]),
            "ks_statistic": d, "ks_pvalue": p}


def pooled(all_rows):
    """Per basin: event count, moments over its events (event- and time-weighted), time per event,
    from the trajectories that visit it (>= VISIT of their events there)."""
    out = {}
    for k, b in enumerate("ABC"):
        rows = [r for r in all_rows if r["cnt"][k] >= VISIT * sum(r["cnt"])]
        n = sum(r["cnt"][k] for r in rows)
        tn = sum(r["tn"][k] for r in rows)
        if n < 1000 or tn < 1000:
            continue
        T = sum(r["tt"][k] for r in rows)
        e1 = [sum(r["e1"][k][s] for r in rows) / n for s in range(3)]
        e2 = [sum(r["e2"][k][s] for r in rows) / n for s in range(3)]
        t1 = [sum(r["t1"][k][s] for r in rows) / T for s in range(3)]
        t2 = [sum(r["t2"][k][s] for r in rows) / T for s in range(3)]
        out[b] = {"events": n, "tau": T / tn, "event_mean": e1, "event_m2": e2, "time_mean": t1, "time_m2": t2,
                  "trajectories": sum(1 for r in rows if r["cnt"][k] > 0)}
    return out


def spread(rows):
    out = {"n": len(rows)}
    for key in ("event_mean", "event_std", "time_mean", "time_std"):
        a = np.array([r[key] for r in rows])
        out[key] = a.mean(axis=0).tolist()
        out[key + "_rel_sd"] = (a.std(axis=0, ddof=1) / a.mean(axis=0)).tolist() if len(rows) > 2 else None
    return out


def tables(fulls, res, t1, fps, alphas, meta):
    table = {}
    for al in alphas:
        zero = [r for r in fulls if r["alpha"] == al and r["x0"] == [0, 0, 0]]
        fpr = [r for r in fulls if r["alpha"] == al and r["x0"] != [0, 0, 0]]
        entry = {
            "fixed_points": fps[repr(al)],
            "screen_counts": res[repr(al)],
            "zero": pooled(zero),
            "zero_pure": {b: spread([r for r in zero if r["basin"] == b and r["purity"] >= PURE])
                          for b in "ABC" if sum(1 for r in zero if r["basin"] == b and r["purity"] >= PURE) > 2},
            "mixed_trajectories": sum(1 for r in zero if r["purity"] < PURE),
        }
        if fpr:
            entry["fixed_point"] = pooled(fpr)
            entry["fixed_point_pure"] = {b: spread([r for r in fpr if r["basin"] == b and r["purity"] >= PURE])
                                         for b in "ABC" if sum(1 for r in fpr if r["basin"] == b and r["purity"] >= PURE) > 2}
        table[repr(al)] = entry
    acf = {}
    for b in "ABC":
        rs = [r for r in fulls if r["alpha"] == 50.0 and "acf" in r and r["basin"] == b and r["purity"] >= PURE]
        if rs:
            arr = np.array([r["acf"] for r in rs])
            acf[b] = {"n": len(rs), "mean": np.round(arr.mean(axis=0), 6).tolist(),
                      "sd": np.round(arr.std(axis=0, ddof=1), 6).tolist()}
    t1a = {k: [r[k] for r in t1] for k in t1[0] if k != "seed"}
    return dict(meta, **{
        "note": "Built by solution/build_expectations.py with gillespie_solver.py; see its docstring.",
        "purity": PURE, "visit": VISIT, "alphas": table, "acf_alpha50": acf,
        "tier1": {k: {"min": float(np.min(v)), "max": float(np.max(v)), "mean": float(np.mean(v)),
                      "sd": float(np.std(v, ddof=1))} for k, v in t1a.items()}})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", required=True, help="every simulated trajectory, for rebuilding the tables (JSON)")
    ap.add_argument("--from-raw", action="store_true", help="rebuild the tables from --raw without simulating")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--screen", type=int, default=1500)
    ap.add_argument("--full", type=int, default=24)
    ap.add_argument("--tier1", type=int, default=3000)
    a = ap.parse_args()
    t0 = time.time()
    alphas = sorted(set(gs.ALPHAS) | {30.0, 50.0, 70.0})
    if a.from_raw:
        raw = json.load(open(a.raw))
        if raw["meta"].get("tier1_distance") != "integer_cdf":
            ap.error("raw Tier 1 summaries predate the discrete KS correction")
    else:
        fps = {al: gs.basin_fixed_points(al) for al in alphas}
        with Pool(a.workers) as pool:
            res = pool.map(screen, [(al, s) for al in alphas for s in range(100000, 100000 + a.screen)], chunksize=50)
            chosen = {}
            for al, s, b in res:
                lst = chosen.setdefault((al, b), [])
                if len(lst) < a.full:
                    lst.append(s)
            jobs = [(al, s, (0, 0, 0), al == 50.0) for (al, b), seeds in chosen.items() for s in seeds]
            fp_jobs = [(al, 200000 + k, tuple(int(round(v)) for v in fp), False)
                       for al in gs.CMP_ALPHAS for b, fp in fps[al].items() for k in range(a.full)]
            fulls = pool.map(full, sorted(jobs + fp_jobs, key=lambda j: not j[3]), chunksize=1)
            t1 = pool.map(tier1, range(1000, 1000 + a.tier1), chunksize=20)
        raw = {"trajectories": fulls, "tier1": t1, "fixed_points": {repr(al): fps[al] for al in alphas},
               "screen_counts": {repr(al): {b: sum(1 for x in res if x[0] == al and x[2] == b) for b in "ABC"}
                                 for al in alphas},
               "meta": {"tier1_distance": "integer_cdf", "screen_events": SCREEN_EVENTS,
                        "screen_seeds": [100000, 100000 + a.screen],
                        "full_per_basin": a.full, "tier1_seeds": [1000, 1000 + a.tier1]}}
        with open(a.raw, "w") as fh:
            json.dump(raw, fh)
    out = tables(raw["trajectories"], raw["screen_counts"], raw["tier1"], raw["fixed_points"], alphas, raw["meta"])
    with open(a.out, "w") as fh:
        json.dump(out, fh)
    print(f"done in {time.time() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
