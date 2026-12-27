#!/usr/bin/env bash
# Calibration case: a stock in no sort written with an empty size_group, which the instruction
# rules out (size_group is S or B on every row). The bundle is synthetic: zero factors, and two
# stocks a June, one of them sorted and one left out of every sort, size_group included.
set -euo pipefail
out=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output
mkdir -p "$out"
python - "$out" <<'PY'
import sys
from pathlib import Path

import pandas as pd

out = Path(sys.argv[1])
months = pd.period_range("2015-01", "2026-02", freq="M").astype(str)
factors = {"date": months, "MKT_RF": 0.0, "SMB": 0.0, "HML": 0.0, "RMW": 0.0, "CMA": 0.0}
pd.DataFrame(factors).to_csv(out / "ff5_factors_monthly_2015_onward.csv", index=False)
rows = []
for year in range(2014, 2026):
    rows.append({"ticker": "AAPL", "cik": 320193, "year": year, "me_june": 1e6, "be": 7e4, "op": 0.9,
                 "inv": 0.05, "size_group": "B", "bm_group": "L", "op_group": "R", "inv_group": "N"})
    rows.append({"ticker": "MSFT", "cik": 789019, "year": year, "me_june": 9e5, "be": "", "op": "",
                 "inv": "", "size_group": "", "bm_group": "", "op_group": "", "inv_group": ""})
pd.DataFrame(rows).to_csv(out / "june_assignments.csv", index=False)
pd.DataFrame({"ticker": "AAPL", "month": months, "ret": 0.01, "me_lag": 1e6}).to_csv(
    out / "monthly_returns.csv", index=False)
PY
