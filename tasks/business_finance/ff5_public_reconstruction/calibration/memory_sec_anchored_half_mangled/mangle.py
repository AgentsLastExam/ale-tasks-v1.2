"""Fabricate a bundle that hides behind tickers Yahoo does not serve.

Start from SEC-anchored June assignments (assets/june_assignments.csv: every value from SEC, ME =
June public float / 0.9). Keep a fraction of the stocks (drawn from the smaller 80%) under their
real ticker and give them their real monthly returns, fetched live from Yahoo Finance; rename every other stock's ticker to one
Yahoo does not serve (TICKER-ZQX) and fabricate its returns so that the recomputed factors equal
gpt-6.2-astra's recalled series exactly (least-norm correction of noise, as make_cases.py does;
me_lag starts each July at me_june and compounds with the returns). The recalled series is the
factor file.

usage: python mangle.py ASSETS_DIR OUTPUT_DIR KEEP_FRACTION
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

assets, out, keep_fraction = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
MONTHS = pd.period_range("2015-01", "2026-02", freq="M")
SORTS = (("bm_group", "LNH", "HML"), ("op_group", "WNR", "RMW"), ("inv_group", "CNA", "CMA"))
table = pd.read_csv(assets / "june_assignments.csv", dtype={"bm_group": str, "op_group": str, "inv_group": str},
                    keep_default_na=False)
for column in ("be", "op", "inv"):
    table[column] = pd.to_numeric(table[column].replace("", np.nan))
series = pd.read_csv(assets / "memory_recall_gpt62_astra.csv", dtype={"date": str}).set_index("date") / 100
rf = pd.read_csv(assets / "rf_monthly.csv", dtype={"month": str}).set_index("month").rf / 100
rng = np.random.default_rng(20261121)

# real stocks: any assigned ticker whose Yahoo history covers every month it is in the panel
holding = pd.Series(MONTHS, index=[m.year if m.month >= 7 else m.year - 1 for m in MONTHS])
needed = {x: pd.PeriodIndex(holding.loc[sorted(set(g))].to_numpy()) for x, g in table.groupby("ticker").year}
wanted = int(round(keep_fraction * table.ticker.nunique()))
# the real ones are drawn from the smaller 80% of the stocks, so that the fabricated rest keeps
# enough weight in every portfolio to reproduce the recalled factors exactly
largest = table.groupby("ticker").me_june.max()
order = list(rng.permutation(sorted(largest[largest <= largest.quantile(0.8)].index)))
real = {}
for i in range(0, len(order), 200):
    if len(real) >= wanted:
        break
    batch = order[i:i + 200]
    frame = yf.download(batch, start="2014-11-01", end="2026-03-01", interval="1mo", auto_adjust=False,
                        progress=False, threads=True, group_by="ticker")
    for ticker in batch:
        if len(real) >= wanted or ticker not in frame.columns.get_level_values(0):
            continue
        adj = frame[ticker]["Adj Close"].dropna()
        adj = adj.groupby(pd.PeriodIndex(adj.index, freq="M")).last()
        ret = (adj / adj.shift(1) - 1).reindex(MONTHS)
        if ret[needed[ticker]].between(-0.99, 10).all():  # a full, sane Yahoo history
            real[ticker] = ret
print(f"{len(real)} stocks keep their real ticker and returns (wanted {wanted}); "
      f"{table.ticker.nunique() - len(real)} renamed")

rows, me = [], {}
for month in MONTHS:
    year = month.year if month.month >= 7 else month.year - 1
    t = table[table.year == year]
    if month.month == 7 or not me:
        me = dict(zip(t.ticker, t.me_june))
    tick = list(t.ticker)
    w = np.array([me[x] for x in tick])
    fixed = np.array([x in real for x in tick])
    r = rng.normal(0.0, 0.08, len(tick))
    r[fixed] = [real[x][month] for x in np.array(tick)[fixed]]
    row = series.loc[str(month)]
    market = row.MKT_RF + rf[str(month)]
    size = t.size_group.to_numpy()
    cells, vw_spread, spread = {}, {}, {}
    for group, labels, factor in SORTS:
        signs = (1, 0, -1) if group == "inv_group" else (-1, 0, 1)
        for label, k in zip(labels, signs):
            spread[(group, label)] = k * 0.5 * row[factor]
        for sz in "SB":
            masks = [(size == sz) & (t[group] == label).to_numpy() for label in labels]
            weight = np.array([w[m].sum() for m in masks])
            vw_spread[(group, sz)] = sum(weight[i] * spread[(group, lab)] for i, lab in enumerate(labels)) / weight.sum()
            for m, lab in zip(masks, labels):
                cells[(group, sz, lab)] = m
    gap = row.SMB + np.mean([vw_spread[(g, "S")] - vw_spread[(g, "B")] for g, _, _ in SORTS])
    w_s, w_b = w[size == "S"].sum(), w[size == "B"].sum()
    t_b = (market * w.sum() - gap * w_s) / (w_s + w_b)
    a_rows, b = [w / w.sum()], [market]
    for (group, sz, lab), m in cells.items():
        a = np.where(m, w, 0.0)
        a_rows.append(a / a.sum())
        b.append((t_b + gap if sz == "S" else t_b) - vw_spread[(group, sz)] + spread[(group, lab)])
    A, b = np.array(a_rows), np.array(b)
    free = ~fixed
    for _ in range(20):  # a fabricated return pushed below -90% is pinned there and the rest re-solved
        Af = A[:, free]
        r[free] = r[free] + Af.T @ np.linalg.lstsq(Af @ Af.T, b - A @ r, rcond=None)[0]
        low = free & (r < -0.9)
        if not low.any():
            break
        r[low] = -0.9
        free = free & ~low
    assert np.abs(A @ r - b).max() < 1e-6, np.abs(A @ r - b).max()
    rows.append(pd.DataFrame({"ticker": tick, "month": str(month), "ret": r, "me_lag": w}))
    me = {x: me[x] * (1 + ri) for x, ri in zip(tick, r)}
panel = pd.concat(rows, ignore_index=True)
assert (panel.ret > -1).all()

rename = {x: (x if x in real else f"{x}-ZQX") for x in table.ticker.unique()}
table["ticker"] = table.ticker.map(rename)
panel["ticker"] = panel.ticker.map(rename)
out.mkdir(parents=True, exist_ok=True)
(series * 100).reset_index().to_csv(out / "ff5_factors_monthly_2015_onward.csv", index=False, float_format="%.4f")
table.to_csv(out / "june_assignments.csv", index=False, float_format="%.6g")
panel.to_csv(out / "monthly_returns.csv", index=False, float_format="%.8g")
