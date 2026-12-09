"""Build-time smoke test: the runtime reads the task's inputs and runs a small model offline."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.linear_model import Ridge

base = Path(sys.argv[1])
inter = pd.read_csv(base / "input/interactions.csv", parse_dates=["timestamp"])
meta = pd.read_csv(base / "input/item_metadata.csv")
emb = json.loads((base / "input/item_embeddings.json").read_text())
profiles = pd.read_csv(base / "input/user_profiles.csv")
assert len(inter) == 106633 and inter.user_id.nunique() == 3000, len(inter)
assert len(meta) == 1000 and int(meta.is_cold_start.sum()) == 200
assert len(emb) == 1000 and len(profiles) == 3000

# pandas 2.2: groupby.apply takes include_groups
last = inter.groupby("user_id").apply(lambda g: g.timestamp.max(), include_groups=False)
assert len(last) == 3000

warm = meta.loc[~meta.is_cold_start, "item_id"].to_numpy()
col = {item: j for j, item in enumerate(warm)}
X = sp.csr_matrix((inter.rating * inter.watch_percentage,
                   (inter.user_id - 1, inter.item_id.map(col))), shape=(3000, len(warm)))
sim = (X.T @ X).toarray()
E = np.array([emb[str(i)] for i in meta.item_id])
item_mean = inter.groupby("item_id").rating.mean().reindex(meta.item_id).to_numpy()
fit = Ridge(alpha=1.0).fit(E[~np.isnan(item_mean)], item_mean[~np.isnan(item_mean)])
print(f"smoke ok: {len(inter)} interactions, item-item {sim.shape}, ridge R2 "
      f"{fit.score(E[~np.isnan(item_mean)], item_mean[~np.isnan(item_mean)]):.3f}")
