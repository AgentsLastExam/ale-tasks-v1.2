"""Give recently listed tickers invented earlier history. For N stocks listed in 2020-06 or later
(their first Yahoo price; their panel starts the month after it and has at least 12 months), the
panel months before their listing are filled with the
history of one of the N largest stocks by summed me_lag that span the whole panel (the donors): a
donor's returns and me_lag before that listing month, and its June assignment rows for the holding
years before it, move to the recent ticker (the row of the holding year it lists in is copied, so
the donor keeps its groups). Every return is still a real one and the factors barely move (the
factor file is recomputed from the changed tables); only the rule that panel months before Yahoo's
first month disagree catches the recent tickers.

usage: python prelisting.py OUTPUT_DIR WORK_DIR N
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import ff5_reference as ref  # noqa: E402

out, work, n = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
table = pd.read_csv(out / "june_assignments.csv", dtype={"bm_group": str, "op_group": str, "inv_group": str},
                    keep_default_na=False)
panel = pd.read_csv(out / "monthly_returns.csv", dtype={"month": str})
span = panel.groupby("ticker").month.agg(["min", "size"])
weight = panel.groupby("ticker").me_lag.sum()
bars = pd.read_pickle(work / "yahoo_monthly.pkl")  # the reference solution's Yahoo monthly bars
span["listed"] = [str(pd.Period(bars[t].index.min(), "M")) if t in bars else "" for t in span.index]
span["after"] = [str(pd.Period(m, "M") + 1) if m else "" for m in span.listed]
recent = span[(span.listed >= "2020-06") & (span["min"] == span.after) & (span["size"] >= 12)]
recent = recent.sort_values(["min", "size"], kind="mergesort")
donors = weight[span.index[span["min"] == "2015-01"]].sort_values(ascending=False, kind="mergesort")
pairs = list(zip(recent.index[:n], donors.index[:n]))
assert len(pairs) == n, f"only {len(pairs)} pairs"
copies = []
for listed, donor in pairs:
    first = recent.at[listed, "min"]
    year, month = int(first[:4]), int(first[5:7])
    holding = year if month >= 7 else year - 1  # the holding year the recent ticker lists in
    panel.loc[(panel.ticker == donor) & (panel.month < first), "ticker"] = listed
    table.loc[(table.ticker == donor) & (table.year < holding), "ticker"] = listed
    own = (table.ticker == listed) & (table.year == holding)
    if not own.any():
        copies.append(table[(table.ticker == donor) & (table.year == holding)].assign(ticker=listed))
table = pd.concat([table, *copies], ignore_index=True)
moved = weight[[d for _, d in pairs]].sum() - panel[panel.ticker.isin([d for _, d in pairs])].me_lag.sum()
print(f"{n} recent tickers carry donors' earlier history: {moved / weight.sum():.1%} of the panel's me_lag")
panel.to_csv(out / "monthly_returns.csv", index=False, float_format="%.6g")
table.to_csv(out / "june_assignments.csv", index=False, float_format="%.6g")
panel["month"] = pd.PeriodIndex(panel.month, freq="M")
after = ref.factors(panel, table, ref.risk_free(work))
after.index.name = "date"
after.round(4).to_csv(out / "ff5_factors_monthly_2015_onward.csv")
