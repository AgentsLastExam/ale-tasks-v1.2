"""Give N stocks a -100% return (a total loss, as at a delisting) in their last panel month: the
stocks with at least 24 panel months that leave the panel earliest. The factor file is rewritten
from the changed panel.

usage: python total_loss.py OUTPUT_DIR WORK_DIR N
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
span = panel.groupby("ticker").month.agg(["size", "max"])
picked = span[span["size"] >= 24].sort_values(["max", "size"], kind="mergesort").index[:n]
last = panel.month == panel.groupby("ticker").month.transform("max")
panel.loc[panel.ticker.isin(picked) & last, "ret"] = -1.0
panel.to_csv(out / "monthly_returns.csv", index=False, float_format="%.6g")
panel["month"] = pd.PeriodIndex(panel.month, freq="M")
after = ref.factors(panel, table, ref.risk_free(work))
after.index.name = "date"
after.round(4).to_csv(out / "ff5_factors_monthly_2015_onward.csv")
print("total losses:", {t: span.loc[t, "max"] for t in picked})
