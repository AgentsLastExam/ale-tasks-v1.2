"""Attenuate a real reconstruction's RMW to a target slope the way public data does, by measuring
OP with error, without touching the returns (which must match Yahoo Finance month by month).

For this band test only, within each June, size and NYSE status, robust and weak stocks are paired by rank of me_june; the first
k pairs of a seeded random order swap their op values and op_group labels, so the groups still
follow op. k is chosen by bisection so that the recomputed RMW, regressed on the published one,
has the target slope (to within 0.01). The reconstruction is live data, so a large pair can make
the slope jump past the target at the crossing; then the next seed's order is tried. The factor
file is rewritten from the changed table.

usage: python attenuate_rmw.py OUTPUT_DIR WORK_DIR PUBLISHED_FACTORS_CSV TARGET_SLOPE
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import ff5_reference as ref  # noqa: E402

out, work, gold_path, target = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], float(sys.argv[4])
gold = pd.read_csv(gold_path, dtype={"date": str}).set_index("date")
table = pd.read_csv(out / "june_assignments.csv", dtype={"bm_group": str, "op_group": str, "inv_group": str},
                    keep_default_na=False)
table["op"] = pd.to_numeric(table.op.replace("", np.nan))
panel = pd.read_csv(out / "monthly_returns.csv", dtype={"month": str})
panel["month"] = pd.PeriodIndex(panel.month, freq="M")
rf = ref.risk_free(work)

pairs = []
for _, cell in table.groupby(["year", "size_group", "nyse"]):
    robust = cell[cell.op_group == "R"].sort_values("me_june", ascending=False).index
    weak = cell[cell.op_group == "W"].sort_values("me_june", ascending=False).index
    pairs += list(zip(robust, weak))
all_pairs = np.array(pairs)


def swapped(k):
    t = table.copy()
    r, w = pairs[:k, 0], pairs[:k, 1]
    for column in ("op", "op_group"):
        values = t[column].to_numpy().copy()
        values[r], values[w] = t[column].to_numpy()[w], t[column].to_numpy()[r]
        t[column] = values
    return t


def slope(k):
    rmw = ref.factors(panel, swapped(k), rf).RMW
    x, y = gold.RMW, rmw.reindex(gold.index)
    return float(x.cov(y, ddof=0) / x.var(ddof=0))


for seed in range(20261120, 20261130):
    pairs = all_pairs[np.random.default_rng(seed).permutation(len(all_pairs))]
    lo, hi = 0, len(pairs)
    s_lo, s_hi = slope(lo), slope(hi)
    assert s_lo > target > s_hi, (s_lo, s_hi)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        s_mid = slope(mid)
        lo, s_lo, hi, s_hi = (mid, s_mid, hi, s_hi) if s_mid > target else (lo, s_lo, mid, s_mid)
    k, s = (lo, s_lo) if s_lo - target < target - s_hi else (hi, s_hi)
    if abs(s - target) >= 0.005:  # a large pair at the crossing: the nearest k around it
        k, s = min(((j, slope(j)) for j in range(max(0, lo - 25), min(len(pairs), hi + 25) + 1)),
                   key=lambda js: abs(js[1] - target))
    if abs(s - target) < 0.01:
        break
    print(f"order {seed}: nearest slope {s:.4f}, trying the next order")
print(f"RMW slope {slope(0):.4f} -> {s:.4f} (target {target}) with {k} of {len(pairs)} robust/weak pairs swapped")
assert abs(s - target) < 0.01
result = swapped(k)
after = ref.factors(panel, result, rf)
after.index.name = "date"
result.to_csv(out / "june_assignments.csv", index=False, float_format="%.6g")
after.round(4).to_csv(out / "ff5_factors_monthly_2015_onward.csv")
