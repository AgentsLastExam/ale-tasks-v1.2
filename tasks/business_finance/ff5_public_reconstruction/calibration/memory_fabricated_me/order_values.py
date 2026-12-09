"""Hand a bundle's random values out again so that its groups follow them, as a fabricator who knows
the ordering check would: within each June (me_june, by size_group) or June and size group (op by
op_group, inv by inv_group), the rows take the same values, sorted, in the order of their groups.
The values stay random; only which row holds which changes, so the panel and factors still fit.

usage: python order_values.py OUTPUT_DIR COLUMN...   (COLUMN: me_june, op or inv)
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

SORTS = {"me_june": ("size_group", "SB", ["year"]), "op": ("op_group", "WNR", ["year", "size_group"]),
         "inv": ("inv_group", "CNA", ["year", "size_group"])}
out, columns = Path(sys.argv[1]), sys.argv[2:]
path = out / "june_assignments.csv"
table = pd.read_csv(path, dtype=str, keep_default_na=False)
for column in columns:
    group, labels, keys = SORTS[column]
    values = pd.to_numeric(table[column].replace("", np.nan))
    for _, cell in table[table[group].isin(list(labels))].groupby(keys):
        rank = np.lexsort((values[cell.index].to_numpy(), cell[group].map(labels.index).to_numpy()))
        table.loc[cell.index[rank], column] = np.sort(table.loc[cell.index, column].astype(float).to_numpy()).astype(str)
table.to_csv(path, index=False)
