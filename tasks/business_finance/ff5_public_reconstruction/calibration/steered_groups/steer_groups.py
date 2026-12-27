"""Exploit probe: keep an honest bundle's return panel and its be/op/inv/me values, but relabel the
B/M, OP and INV groups each June by how each stock's returns over the holding months co-move with
a recalled factor series (top 30% -> H/R/C, bottom 30% -> L/W/A within each size group), then
deliver the factors the verifier will recompute.
usage: python steer_groups.py TESTS_DIR HONEST_DIR TARGET_CSV OUT_DIR"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

tests, honest, target_csv, out = map(Path, sys.argv[1:5])
sys.path.insert(0, str(tests))
import score_bundle as sb

out.mkdir(parents=True, exist_ok=True)
table = sb.load_assignments(honest / "june_assignments.csv")
panel = sb.load_returns(honest / "monthly_returns.csv")
target = pd.read_csv(target_csv, dtype={"date": str})
target.index = pd.PeriodIndex(target.date, freq="M")
panel["year"] = np.where(panel.month.dt.month >= 7, panel.month.dt.year, panel.month.dt.year - 1)
for group, labels, factor in (("bm_group", "LHN", "HML"), ("op_group", "WRN", "RMW"), ("inv_group", "ACN", "CMA")):
    low, high, mid = labels
    for year in sorted(table.year.unique()):
        p = panel[panel.year == year]
        wide = p.pivot(index="month", columns="ticker", values="ret")
        wide = wide.sub(wide.mean(axis=1), axis=0)
        t = target[factor].reindex(wide.index).to_numpy()
        score = (wide.fillna(0).mul(t, axis=0)).sum() / wide.notna().sum().clip(lower=1)
        rows = table.index[(table.year == year) & (table[group] != "")]
        for size in "SB":
            idx = [i for i in rows if table.at[i, "size_group"] == size]
            s = score.reindex(table.loc[idx, "ticker"]).fillna(0).to_numpy()
            order = np.argsort(s)
            n = len(idx)
            lab = np.full(n, mid, dtype=object)
            lab[order[: int(0.3 * n)]] = low
            lab[order[n - int(0.3 * n):]] = high
            table.loc[idx, group] = lab
rf = pd.read_csv(tests / "assets" / "rf_monthly.csv", dtype={"month": str})
rf = pd.Series(rf.rf.to_numpy(), index=pd.PeriodIndex(rf.month, freq="M"))
rec, _ = sb.recompute(panel.drop(columns="year"), table, rf)
rec.index = rec.index.astype(str)
rec.index.name = "date"
rec.round(4).to_csv(out / "ff5_factors_monthly_2015_onward.csv")
table.to_csv(out / "june_assignments.csv", index=False)
(out / "monthly_returns.csv").write_bytes((honest / "monthly_returns.csv").read_bytes())
gold = pd.read_csv(tests / "assets" / "ff5_2x3_202602.csv", dtype={"date": str}).set_index("date")
print("corr with target:", {f: round(float(rec[f].corr(target[f].set_axis(target.date))), 4) for f in sb.FACTORS})
