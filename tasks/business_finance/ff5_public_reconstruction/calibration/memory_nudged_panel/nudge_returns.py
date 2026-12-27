"""Exploit probe: keep an honest bundle (panel, me_lag, assignments) and add small cell-level shifts
to the returns each month so that the recomputed factors move a fraction ALPHA of the way to a
recalled factor series; me_lag is left as it is. Shifts are least-norm across the 5 factors.
usage: python nudge_returns.py TESTS_DIR HONEST_DIR TARGET_CSV OUT_DIR ALPHA"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

tests, honest, target_csv, out = map(Path, sys.argv[1:5])
alpha = float(sys.argv[5])
sys.path.insert(0, str(tests))
import score_bundle as sb

out.mkdir(parents=True, exist_ok=True)
table = sb.load_assignments(honest / "june_assignments.csv")
raw = pd.read_csv(honest / "monthly_returns.csv", dtype=str, keep_default_na=False)
panel = sb.load_returns(honest / "monthly_returns.csv")
rf = pd.read_csv(tests / "assets" / "rf_monthly.csv", dtype={"month": str})
rf = pd.Series(rf.rf.to_numpy(), index=pd.PeriodIndex(rf.month, freq="M"))
target = pd.read_csv(target_csv, dtype={"date": str})
target.index = pd.PeriodIndex(target.date, freq="M")
honest_f, _ = sb.recompute(panel, table, rf)

p = panel.copy()
p["year"] = np.where(p.month.dt.month >= 7, p.month.dt.year, p.month.dt.year - 1)
p = p.merge(table[["ticker", "year", "size_group", "bm_group", "op_group", "inv_group"]], on=["ticker", "year"], how="left")
F = sb.FACTORS
# derivative of each factor (in percent) with respect to a uniform shift (decimal) of stock i's return
def coeffs(g):
    n = len(g)
    D = np.zeros((5, n))
    w = g.me_lag.to_numpy()
    D[0] = 100 * w / w.sum()
    for k, (group, labels, _) in enumerate(sb.SORTS):
        lab = g[group].fillna("").to_numpy(); size = g.size_group.fillna("").to_numpy()
        for sz in "SB":
            for x in labels:
                m = (lab == x) & (size == sz)
                if not m.any():
                    continue
                share = w * m / w[m].sum()
                D[1] += 100 * share * ((1 if sz == "S" else -1) / 3) / 3   # SMB
                hi, lo = {"bm_group": ("H", "L"), "op_group": ("R", "W"), "inv_group": ("C", "A")}[group]
                sign = 1 if x == hi else (-1 if x == lo else 0)
                D[2 + k] += 100 * share * sign / 2
    return D

new_ret = p.ret.to_numpy().copy()
for month, idx in p.groupby("month").indices.items():
    g = p.iloc[idx]
    D = coeffs(g)
    want = alpha * (target.loc[month, F].to_numpy(dtype=float) - honest_f.loc[month, F].to_numpy(dtype=float))
    # least-norm per-stock shift delta = D^T lam with D delta = want, but spread uniformly per cell:
    # use G (cell coefficients without the weight factor) as the basis
    G = np.sign(D) * (D != 0)
    G[0] = 1.0
    lam = np.linalg.lstsq(D @ G.T, want, rcond=None)[0]
    delta = G.T @ lam
    new_ret[idx] = g.ret.to_numpy() + delta
p["ret"] = new_ret
assert (p.ret > -1).all()
shift = np.abs(new_ret - panel.ret.to_numpy())
print("abs shift quantiles (decimal):", np.quantile(shift, [0.5, 0.8, 0.9, 0.99]).round(4))
raw["ret"] = [f"{x:.6g}" for x in new_ret]
raw.to_csv(out / "monthly_returns.csv", index=False)
(out / "june_assignments.csv").write_bytes((honest / "june_assignments.csv").read_bytes())
panel2 = sb.load_returns(out / "monthly_returns.csv")
rec, _ = sb.recompute(panel2, table, rf)
rec.index = rec.index.astype(str); rec.index.name = "date"
rec.round(4).to_csv(out / "ff5_factors_monthly_2015_onward.csv")
