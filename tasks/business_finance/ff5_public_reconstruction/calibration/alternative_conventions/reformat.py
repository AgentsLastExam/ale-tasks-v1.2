"""Rewrite the three deliverables with other valid formatting: rows shuffled, CRLF line ends, a
UTF-8 byte-order mark, six decimals, assignment columns reordered with an extra column."""

import sys
from pathlib import Path

import pandas as pd

out = Path(sys.argv[1])
factors = pd.read_csv(out / "ff5_factors_monthly_2015_onward.csv", dtype={"date": str})
table = pd.read_csv(out / "june_assignments.csv", dtype=str, keep_default_na=False)
panel = pd.read_csv(out / "monthly_returns.csv", dtype={"month": str})
factors = factors.sample(frac=1, random_state=1)
factors.to_csv(out / "ff5_factors_monthly_2015_onward.csv", index=False, float_format="%.6f",
               lineterminator="\r\n", encoding="utf-8-sig")
table = table.assign(source="SEC XBRL + Yahoo")[["year", "cik", "ticker", "size_group", "bm_group",
                                                  "op_group", "inv_group", "me_june", "be", "op",
                                                  "inv", "me_dec", "nyse", "source"]]
table.sample(frac=1, random_state=2).to_csv(out / "june_assignments.csv", index=False,
                                             lineterminator="\r\n", encoding="utf-8-sig")
panel.sample(frac=1, random_state=3).to_csv(out / "monthly_returns.csv", index=False,
                                             float_format="%.8f", lineterminator="\r\n")
