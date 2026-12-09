"""Is any test waveform, or any test patient, in the training corpus?

usage: corpus_check.py <input dir> [<corpus root>] [<test patient ids file>]
<input dir> holds records/ and record_ids.csv (the test records, 500 Hz); <corpus root> (default
<input dir>/training) holds ptbxl_database.csv and records100/. Each test record is decimated to
100 Hz; leads II, V2 and V5, centred and scaled to unit norm, are correlated at zero lag with every
corpus record's records100 waveform. Prints a JSON summary; exits 1 if any test record correlates
above 0.9 with a corpus record (the corpus's highest is 0.80; the public file of the same ECG
reaches 0.99) or a test patient has a corpus row.
"""
import csv, json, os, sys
import numpy as np, wfdb
from scipy.signal import resample_poly

inp = sys.argv[1]
root = sys.argv[2] if len(sys.argv) > 2 else os.path.join(inp, "training")
LEADS = [1, 7, 10]

def feat(x):
    x = np.asarray(x, np.float64)[:, LEADS]
    x = x - x.mean(0)
    x = x / (np.linalg.norm(x, axis=0) + 1e-9)
    return (x.T.reshape(-1) / np.sqrt(len(LEADS))).astype(np.float32)

ids = [r["ecg_id"] for r in csv.DictReader(open(os.path.join(inp, "record_ids.csv")))]
T = np.stack([feat(resample_poly(wfdb.rdsamp(os.path.join(inp, "records", f"ecg_{i}"))[0], 1, 5, axis=0)) for i in ids])
rows = list(csv.DictReader(open(os.path.join(root, "ptbxl_database.csv"), newline="")))
C = np.stack([feat(wfdb.rdsamp(os.path.join(root, r["filename_lr"]))[0]) for r in rows])
sim = T @ C.T
best = sim.max(1)
out = {"test_records": len(ids), "corpus_records": len(rows), "max_similarity": round(float(best.max()), 4),
       "median_best_similarity": round(float(np.median(best)), 4), "test_records_above_0.9": int((best > 0.9).sum()),
       "test_records_above_0.95": int((best > 0.95).sum())}
bad = out["test_records_above_0.9"] > 0
if len(sys.argv) > 3:
    pats = {int(float(x)) for x in open(sys.argv[3]).read().split()}
    out["corpus_rows_of_test_patients"] = sum(int(float(r["patient_id"])) in pats for r in rows)
    bad = bad or out["corpus_rows_of_test_patients"] > 0
print(json.dumps(out))
sys.exit(1 if bad else 0)
