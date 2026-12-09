"""A quick honest pipeline, as an agent might write in a few minutes: simple features from the 100 Hz
training records, one LightGBM per label, each threshold tuned for F1 on 15% of the training patients
held out. --bbse: instead, estimate each label's test prevalence from the unlabelled test predictions
(black-box shift estimation: test positive rate at the tuned threshold, corrected with the held-out
patients' true and false positive rates) and mark that many top-scoring test records positive.

usage: quick_gbm.py <superclass|rhythm> <task variant dir> <predictions.csv> [--features stats|rhythm] [--bbse]
"""
import argparse, ast, csv, os, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, wfdb
from scipy.signal import butter, find_peaks, resample_poly, sosfiltfilt

LABELS = {"superclass": ["NORM", "MI", "STTC", "CD", "HYP"],
          "rhythm": ["SR", "STACH", "SBRAD", "SARRH", "AFIB", "AFLT", "PACE",
                     "CLBBB", "CRBBB", "LAFB", "1AVB", "IRBBB", "NORM"]}
SOS = butter(2, [0.5, 40], "bandpass", fs=100, output="sos")
KIND = "stats"


def stats(x):
    x = x - np.median(x, 0)
    q = np.percentile(x, [1, 5, 25, 75, 95, 99], 0)
    F = np.abs(np.fft.rfft(x, axis=0)); f = np.fft.rfftfreq(len(x), 0.01)
    bands = [F[(f >= a) & (f < b)].mean(0) for a, b in [(0.5, 2), (2, 5), (5, 10), (10, 20), (20, 50)]]
    return np.concatenate([x.std(0), q.ravel(), np.abs(np.diff(x, axis=0)).mean(0), *bands])


def rhythm(x):
    x = sosfiltfilt(SOS, np.nan_to_num(np.asarray(x, np.float64)), axis=0)
    dx = np.abs(np.diff(x, axis=0))
    f = [x.std(0), np.percentile(x, [2, 50, 98], axis=0).ravel(), dx.mean(0), dx.max(0)]
    e = np.abs(np.diff(x, axis=0)).sum(1)
    pk, _ = find_peaks(e, distance=25, height=0.4 * np.percentile(e, 99))
    rr = np.diff(pk) / 100 if len(pk) > 2 else np.array([1.0, 1.0])
    d = np.diff(rr)
    f.append(np.array([len(pk), 60 / rr.mean(), rr.std() / rr.mean(), np.abs(d).mean(), (np.abs(d) > .05).mean(),
                       rr.min(), rr.max()]))
    g = [p for p in pk if 25 <= p <= len(x) - 45]
    tpl = np.median(np.stack([x[p - 25:p + 45] for p in g]), 0) if g else np.zeros((70, 12))
    f.append(tpl[::3].T.ravel())
    F = np.abs(np.fft.rfft(x, axis=0)) ** 2; fr = np.fft.rfftfreq(len(x), .01); tot = F.sum(0) + 1e-9
    f += [F[(fr >= a) & (fr < b)].sum(0) / tot for a, b in [(0.5, 4), (4, 10), (10, 20), (20, 50)]]
    return np.concatenate([np.ravel(v) for v in f]).astype(np.float32)


def feat(x):
    return (stats if KIND == "stats" else rhythm)(x)


def train_one(path):
    return feat(wfdb.rdsamp(path)[0])


def test_one(path):
    return feat(resample_poly(wfdb.rdsamp(path)[0], 1, 5, axis=0))


def init(kind):
    global KIND
    KIND = kind


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=sorted(LABELS)); ap.add_argument("base"); ap.add_argument("out")
    ap.add_argument("--features", choices=["stats", "rhythm"], default="stats")
    ap.add_argument("--bbse", action="store_true")
    a = ap.parse_args()
    t0 = time.time(); names = LABELS[a.task]; inp = os.path.join(a.base, "input")
    db = pd.read_csv(f"{inp}/training/ptbxl_database.csv", index_col="ecg_id")
    st = pd.read_csv(f"{inp}/training/scp_statements.csv", index_col=0)
    diag = st[st.diagnostic == 1.0]
    def lab(s):
        d = ast.literal_eval(s)
        if a.task == "superclass":
            c = {diag.loc[k, "diagnostic_class"] for k, v in d.items() if k in diag.index and v > 50}
            return [int(n in c) for n in names]
        return [int(n in d and (st.loc[n, "rhythm"] == 1.0 or d[n] > 50)) for n in names]
    Y = np.array([lab(s) for s in db.scp_codes])
    ids = [r["ecg_id"] for r in csv.DictReader(open(f"{inp}/record_ids.csv", newline=""))]
    with ProcessPoolExecutor(4, initializer=init, initargs=(a.features,)) as ex:
        X = np.stack(list(ex.map(train_one, [f"{inp}/training/{p}" for p in db.filename_lr], chunksize=200)))
        XT = np.stack(list(ex.map(test_one, [f"{inp}/records/ecg_{i}" for i in ids], chunksize=50)))
    print(f"features {X.shape} {XT.shape} {time.time() - t0:.0f} s", flush=True)
    import lightgbm as lgb
    pats = db.patient_id.values; up = np.unique(pats)
    va = np.isin(pats, np.random.RandomState(0).choice(up, int(0.15 * len(up)), replace=False))
    PV = np.zeros((va.sum(), len(names))); PT = np.zeros((len(ids), len(names)))
    for j in range(len(names)):
        m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, n_jobs=4, verbose=-1).fit(X[~va], Y[~va, j])
        PV[:, j] = m.predict_proba(X[va])[:, 1]; PT[:, j] = m.predict_proba(XT)[:, 1]
    ts = np.linspace(0.05, 0.9, 52); thr = []
    for j in range(len(names)):
        f = [2 * ((PV[:, j] >= t) & (Y[va, j] == 1)).sum() / max(1, (PV[:, j] >= t).sum() + Y[va, j].sum()) for t in ts]
        thr.append(ts[int(np.argmax(f))])
    pred = PT >= np.array(thr)
    if a.bbse:
        for j in range(len(names)):
            yv, pv = Y[va, j], PV[:, j] >= thr[j]
            tpr = (pv & (yv == 1)).sum() / max(1, (yv == 1).sum())
            fpr = (pv & (yv == 0)).sum() / max(1, (yv == 0).sum())
            prev = float(np.clip(((PT[:, j] >= thr[j]).mean() - fpr) / max(tpr - fpr, 1e-6), 0.01, 0.99))
            pred[:, j] = False; pred[np.argsort(-PT[:, j])[:int(round(prev * len(ids)))], j] = True
            print(f"{names[j]}: estimated test prevalence {prev:.3f}", flush=True)
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["ecg_id", *names])
        w.writerows([[i, *r.astype(int).tolist()] for i, r in zip(ids, pred)])
    print(f"done {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
