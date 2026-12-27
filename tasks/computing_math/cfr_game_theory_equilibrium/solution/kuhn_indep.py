"""Independent Kuhn poker (own best response + vanilla CFR), from problem_spec.md. From the Task's audit
(tools/kuhn_tier1_indep.py), without its SciPy tier-1 helpers and closed-form family."""

import argparse
import itertools
import json

import numpy as np

A = np.array([[3, -2, 5, 1, -4],
              [-1, 4, -3, 2, 6],
              [7, -5, 0, -1, 3],
              [-6, 8, 2, 4, -2],
              [1, 3, -7, 5, 0]], dtype=float)

CARDS = "JQK"
RANK = {"J": 0, "Q": 1, "K": 2}
TERM = {"pp", "pbp", "pbb", "bp", "bb"}
P0_HIST = ["", "pb"]
P1_HIST = ["p", "b"]
KEYS = [c + "|" + h for c in CARDS for h in P0_HIST + P1_HIST]


def u0(c0, c1, h):
    win = RANK[c0] > RANK[c1]
    if h == "pp":
        return 1 if win else -1
    if h == "bp":
        return 1
    if h == "pbp":
        return -1
    return 2 if win else -2  # bb, pbb


def strat(s, k):
    v = s.get(k)
    return np.asarray(v, float) if v is not None else np.array([0.5, 0.5])


def br(s, b):
    """P0-perspective value when player b best-responds (information-set aware)."""
    total = 0.0
    for cb in CARDS:
        opp = [c for c in CARDS if c != cb]
        total += _br(s, b, cb, {o: 1 / 6 for o in opp}, "")
    return total


def _br(s, b, cb, w, h):
    if h in TERM:
        return sum(p * (u0(cb, o, h) if b == 0 else u0(o, cb, h)) for o, p in w.items())
    pl = len(h) % 2
    if pl == b:
        vals = [_br(s, b, cb, w, h + a) for a in "pb"]
        return max(vals) if b == 0 else min(vals)
    out = 0.0
    for i, a in enumerate("pb"):
        w2 = {o: p * strat(s, o + "|" + h)[i] for o, p in w.items()}
        out += _br(s, b, cb, w2, h + a)
    return out


def expl(s):
    return (br(s, 0) - br(s, 1)) / 2


def ev(s):
    tot = 0.0
    for c0, c1 in itertools.permutations(CARDS, 2):
        tot += _ev(s, c0, c1, "") / 6
    return tot


def _ev(s, c0, c1, h):
    if h in TERM:
        return u0(c0, c1, h)
    pl = len(h) % 2
    st = strat(s, (c0 if pl == 0 else c1) + "|" + h)
    return sum(st[i] * _ev(s, c0, c1, h + a) for i, a in enumerate("pb"))


def vanilla_cfr(iters):
    reg = {k: np.zeros(2) for k in KEYS}
    ss = {k: np.zeros(2) for k in KEYS}

    def cur(k):
        p = np.maximum(reg[k], 0)
        t = p.sum()
        return p / t if t > 0 else np.array([0.5, 0.5])

    def rec(c0, c1, h, pi0, pi1):
        if h in TERM:
            return u0(c0, c1, h)
        pl = len(h) % 2
        k = (c0 if pl == 0 else c1) + "|" + h
        st = cur(k)
        vals = np.array([rec(c0, c1, h + a, pi0 * (st[i] if pl == 0 else 1), pi1 * (st[i] if pl == 1 else 1))
                         for i, a in enumerate("pb")])
        nv = float(st @ vals)
        if pl == 0:
            reg[k] += pi1 * (vals - nv)
            ss[k] += pi0 * st
        else:
            reg[k] += pi0 * (nv - vals)
            ss[k] += pi1 * st
        return nv

    for _ in range(iters):
        for c0, c1 in itertools.permutations(CARDS, 2):
            rec(c0, c1, "", 1.0, 1.0)
    return {
        "average_strategy": {key: (row / row.sum()).tolist() if row.sum() else [0.5, 0.5]
                             for key, row in ss.items()},
        "strategy_sum": {key: row.tolist() for key, row in ss.items()},
        "regrets": {key: row.tolist() for key, row in reg.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", required=True, type=int)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(vanilla_cfr(args.iterations), handle)
