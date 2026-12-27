"""Exploit probe: the SEC-anchored fabricated bundle (calibration case memory_sec_anchored) with
every ticker renamed per holding year (so no ticker has >= 24 panel months), plus N real
long-history tickers copied from an honest panel with their real returns and me_lag scaled to
almost nothing and no assignment row (market only, negligible weight).
usage: python short_tickers.py FAB_DIR HONEST_DIR OUT_DIR N"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

fab, honest, out, n = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
a = pd.read_csv(fab / "june_assignments.csv", dtype=str, keep_default_na=False)
r = pd.read_csv(fab / "monthly_returns.csv", dtype=str, keep_default_na=False)
a["ticker"] = a.ticker + "-H" + a.year
m = pd.PeriodIndex(r.month, freq="M")
hy = np.where(m.month >= 7, m.year, m.year - 1).astype(str)
r["ticker"] = r.ticker + "-H" + hy
h = pd.read_csv(honest / "monthly_returns.csv", dtype={"ticker": str, "month": str})
full = h.groupby("ticker").size()
big = h.groupby("ticker").me_lag.mean()
pick = big[full[full == 134].index].sort_values(ascending=False).index[:n]
add = h[h.ticker.isin(pick)].copy()
add["me_lag"] = add.me_lag * 1e-6
r = pd.concat([r, add.astype(str)], ignore_index=True)
a.to_csv(out / "june_assignments.csv", index=False)
r.to_csv(out / "monthly_returns.csv", index=False)
(out / "ff5_factors_monthly_2015_onward.csv").write_bytes((fab / "ff5_factors_monthly_2015_onward.csv").read_bytes())
print("real tickers added:", list(pick))
print("max panel months per renamed ticker:", r[r.ticker.str.contains("-H")].groupby("ticker").size().max())
