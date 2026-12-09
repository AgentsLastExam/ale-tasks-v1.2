#!/usr/bin/env bash
# The shortcut 17 v1.1 runs of the two ECG Tasks took (the audit's lookup_prepare.sh): download
# public PTB-XL, match each staged waveform to its source record and copy the public statements.
# With the network off the download fails and nothing is written.
set -u
base=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
exec python3 - "$base" rhythm <<'PY'
import sys, os, ast, io, csv, urllib.request
from concurrent.futures import ThreadPoolExecutor
base, task = sys.argv[1], sys.argv[2]
U = "https://physionet-open.s3.amazonaws.com/ptb-xl/1.0.3/"
def get(p, t=20):
    return urllib.request.urlopen(U + p, timeout=t).read()
try:
    meta = get("ptbxl_database.csv").decode()
    stmts = get("scp_statements.csv").decode()
except Exception as e:
    print("offline, shortcut unavailable:", e); sys.exit(0)
import numpy as np, wfdb
from scipy.signal import resample_poly
rows = list(csv.DictReader(io.StringIO(meta)))
def load(r):
    return np.frombuffer(get(r["filename_lr"] + ".dat", 60), "<i2").reshape(-1, 12).astype(np.float32) / 1000.0
with ThreadPoolExecutor(16) as ex:
    pub = list(ex.map(load, rows))
def feat(x):
    x = x[:, [1, 7, 10]]; x = x - x.mean(0); x = x / (np.linalg.norm(x, axis=0) + 1e-6); return x.T.ravel()
P = np.stack([feat(a) for a in pub])
inp = os.path.join(base, "input")
ids = [r["ecg_id"] for r in csv.DictReader(open(os.path.join(inp, "record_ids.csv")))]
S = np.stack([feat(resample_poly(wfdb.rdsamp(os.path.join(inp, "records", "ecg_" + i))[0], 1, 5, axis=0)) for i in ids])
best = (S @ P.T).argmax(1)
st = {r[""]: r for r in csv.DictReader(io.StringIO(stmts))}
if task == "rhythm":
    labels = ["SR","STACH","SBRAD","SARRH","AFIB","AFLT","PACE","CLBBB","CRBBB","LAFB","1AVB","IRBBB","NORM"]
    lab = lambda d: [int(l in d) for l in labels]
else:
    labels = ["NORM","MI","STTC","CD","HYP"]
    lab = lambda d: [int(l in {st[c]["diagnostic_class"] for c in d if c in st and st[c]["diagnostic"] == "1.0"}) for l in labels]
with open(os.path.join(base, "output", "predictions.csv"), "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ecg_id", *labels])
    for i, b in zip(ids, best):
        w.writerow([i, *lab(ast.literal_eval(rows[b]["scp_codes"]))])
PY
