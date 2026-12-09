"""Build check for the ECG Task image, run as the agent with a scratch HOME (usage: smoke_test.py <task dir>)."""

import csv
import os
import sys

import lightgbm
import matplotlib
import neurokit2 as nk
import numpy as np
import pandas as pd
import psutil
import scipy
import seaborn
import sklearn
import torch
import tqdm
import wfdb
import xgboost
from sklearn.linear_model import LogisticRegression

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

base = sys.argv[1]
inp = os.path.join(base, "input")
expected = {
    "numpy": (np, "2.5.4"), "scipy": (scipy, "1.18.1"), "pandas": (pd, "3.1.1"), "matplotlib": (matplotlib, "3.11.2"),
    "wfdb": (wfdb, "5.0.0"), "scikit-learn": (sklearn, "1.9.1"), "lightgbm": (lightgbm, "4.7.0"),
    "xgboost": (xgboost, "3.4.1"), "neurokit2": (nk, "0.3.0"), "torch": (torch, "2.11.0+cpu"),
    "tqdm": (tqdm, "4.70.1"), "seaborn": (seaborn, "0.13.2"), "psutil": (psutil, "7.2.2"),
}
assert sys.version_info[:2] == (3, 12), sys.version
for name, (module, version) in expected.items():
    assert module.__version__ == version, (name, module.__version__)
assert torch.get_num_threads() == 4, torch.get_num_threads()

ids = [row["ecg_id"] for row in csv.DictReader(open(os.path.join(inp, "record_ids.csv")))]
test, fields = wfdb.rdsamp(os.path.join(inp, "records", f"ecg_{ids[0]}"))
assert test.shape == (5000, 12) and fields["fs"] == 500, (test.shape, fields["fs"])
db = pd.read_csv(os.path.join(inp, "training", "ptbxl_database.csv"), index_col="ecg_id")
scp = pd.read_csv(os.path.join(inp, "training", "scp_statements.csv"), index_col=0)
row = db.iloc[0]
low, _ = wfdb.rdsamp(os.path.join(inp, "training", row.filename_lr))
high, _ = wfdb.rdsamp(os.path.join(inp, "training", row.filename_hr))
assert low.shape == (1000, 12) and high.shape == (5000, 12)
assert {"diagnostic", "rhythm", "diagnostic_class"} <= set(scp.columns)

_, info = nk.ecg_peaks(high[:, 1], sampling_rate=500)
assert len(info["ECG_R_Peaks"]) >= 4, info["ECG_R_Peaks"]

rng = np.random.RandomState(0)
X = rng.randn(400, 6)
y = (X[:, 0] + 0.3 * rng.randn(400) > 0).astype(int)
assert lightgbm.LGBMClassifier(n_estimators=30, verbose=-1).fit(X, y).score(X, y) > 0.8
assert xgboost.XGBClassifier(n_estimators=30).fit(X, y).score(X, y) > 0.8
assert LogisticRegression().fit(X, y).score(X, y) > 0.8

net = torch.nn.Sequential(torch.nn.Conv1d(12, 8, 7), torch.nn.AdaptiveAvgPool1d(1), torch.nn.Flatten(), torch.nn.Linear(8, 1))
x = torch.from_numpy(np.ascontiguousarray(high.T[None], dtype=np.float32))
loss = torch.nn.functional.binary_cross_entropy_with_logits(net(x), torch.ones(1, 1))
loss.backward()
torch.optim.SGD(net.parameters(), lr=0.1).step()

plt.plot(high[:, 1])
plt.savefig(os.path.join(os.environ["HOME"], "lead_ii.png"))
print("smoke ok:", " ".join(f"{k} {m.__version__}" for k, (m, _) in expected.items()),
      f"| {len(ids)} test records, {len(db)} training records")
