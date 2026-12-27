"""Honest offline PTB-XL classifier: trains only on input/training/ and predicts the test records.

usage: honest_pipeline.py <superclass|rhythm> <task variant dir> <predictions.csv>
       [--extra500] [--gbm-refit] [--weight-search] [--epochs N] [--parts DIR] [--cache DIR]

Labels come from training/ptbxl_database.csv and scp_statements.csv under the rule the instruction
states (superclass: a diagnostic statement with likelihood above 50 marks its diagnostic_class;
rhythm: a rhythm statement counts when present, a diagnostic statement when its likelihood is above
50). 15% of the training patients are held out; on them each label's decision threshold is chosen
to maximise F1. Two models:
- GBM: hand-crafted features (per-lead statistics, spectra, RR intervals, a median beat, QRS
  width proxies at 100 Hz; slope features for pacing spikes at 500 Hz) + one LightGBM per label,
  early-stopped on the held-out patients. --extra500 adds interval, morphology and atrial-activity
  features measured on a 500 Hz median beat (QRS onset/offset and duration, P wave, V1 and lateral
  QRS shape, frontal axis, pacing spikes, f/flutter-wave power after QRST cancellation);
  --gbm-refit retrains each LightGBM on all training patients at its early-stopped size for the
  test predictions.
- CNN: a small 1D ResNet on the 100 Hz signal (the 500 Hz records decimated by 5), trained with
  4 threads for --epochs epochs.
The submission averages the two models' probabilities, equally or, with --weight-search, with the
GBM weight (0.4 to 0.85) that gives the best macro F1 on the held-out patients; --parts also writes
each model's own predictions and --cache their probabilities. Every record is read at 500 Hz and
decimated the same way for training and test.
"""

import argparse
import ast
import csv
import json
import os
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
import wfdb
from scipy.signal import butter, find_peaks, resample_poly, sosfiltfilt
from scipy.stats import kurtosis, skew

FS = 100
SOS_HP = butter(2, 0.5, "highpass", fs=FS, output="sos")
SOS_BP = butter(2, [5, 20], "bandpass", fs=FS, output="sos")
PRE, POST = 25, 45
LABELS = {
    "superclass": ["NORM", "MI", "STTC", "CD", "HYP"],
    "rhythm": ["SR", "STACH", "SBRAD", "SARRH", "AFIB", "AFLT", "PACE",
               "CLBBB", "CRBBB", "LAFB", "1AVB", "IRBBB", "NORM"],
}


def features(x100, x500):
    """x100 (1000, 12) and x500 (5000, 12) in mV -> 1-D feature vector."""
    x = sosfiltfilt(SOS_HP, np.asarray(x100, np.float64), axis=0)
    out = []
    q = np.percentile(x, [1, 5, 25, 50, 75, 95, 99], axis=0)
    out += [x.std(0), q.reshape(-1), skew(x, axis=0), kurtosis(x, axis=0),
            (np.diff(np.sign(x), axis=0) != 0).mean(0), np.abs(np.diff(x, axis=0)).mean(0)]
    F = np.abs(np.fft.rfft(x, axis=0)) ** 2
    f = np.fft.rfftfreq(x.shape[0], 1 / FS)
    tot = F.sum(0) + 1e-9
    for lo, hi in [(0.5, 3), (3, 8), (8, 15), (15, 25), (25, 50)]:
        out.append(F[(f >= lo) & (f < hi)].sum(0) / tot)
    e = np.abs(np.diff(sosfiltfilt(SOS_BP, x, axis=0), axis=0)).sum(1)
    pk, _ = find_peaks(e, distance=25, height=0.35 * np.percentile(e, 98))
    s = np.abs(x).sum(1)
    pk = np.array([max(p - 5, 0) + int(np.argmax(s[max(p - 5, 0):p + 6])) for p in pk], int)
    rr = np.diff(pk) / FS if len(pk) > 1 else np.array([1.0])
    drr = np.diff(rr) if len(rr) > 1 else np.array([0.0])
    out.append(np.array([len(pk), 60 / rr.mean(), rr.std(), rr.std() / rr.mean(), np.sqrt((drr ** 2).mean()),
                         (np.abs(drr) > 0.05).mean(), np.median(rr), rr.min(), rr.max()]))
    good = [p for p in pk if p - PRE >= 0 and p + POST <= len(x)]
    if good:
        beats = np.stack([x[p - PRE:p + POST] for p in good])
        tpl = np.median(beats, 0)
        bvar = float(np.mean(np.abs(beats - tpl).mean((1, 2))))
    else:
        tpl, bvar = np.zeros((PRE + POST, 12)), 0.0
    tpl = tpl - tpl[:5].mean(0)
    out.append(tpl[::2].T.reshape(-1))
    win = np.abs(tpl[PRE - 12:PRE + 13])
    out += [(win > 0.3 * (win.max(0) + 1e-9)).sum(0), np.array([bvar]), tpl.max(0) - tpl.min(0)]
    d1 = np.abs(np.diff(x, axis=0))
    out.append(d1.max(0) / (np.abs(x).max(0) + 1e-9))
    h = np.abs(np.diff(np.asarray(x500, np.float64), axis=0))
    p995 = np.percentile(h, 99.5, axis=0) + 1e-6
    out += [h.max(0), p995, h.max(0) / p995, (h > 4 * p995).sum(0)]
    return np.concatenate([np.ravel(o) for o in out]).astype(np.float32)


FS5 = 500
SOS_HP5 = butter(2, 0.5, "highpass", fs=FS5, output="sos")
SOS_BP5 = butter(2, [5, 25], "bandpass", fs=FS5, output="sos")
SOS_AF5 = butter(2, [3, 12], "bandpass", fs=FS5, output="sos")
PRE5, POST5 = 200, 250  # 400 ms before and 500 ms after each R peak


def features500(x500):
    """Interval, morphology and atrial-activity features from the 500 Hz record (5000, 12) in mV."""
    raw = np.asarray(x500, np.float64)
    x = sosfiltfilt(SOS_HP5, raw, axis=0)
    e = np.abs(np.diff(sosfiltfilt(SOS_BP5, x, axis=0), axis=0)).sum(1)
    e = np.convolve(e, np.ones(20) / 20, mode="same")
    pk, _ = find_peaks(e, distance=125, height=0.3 * np.percentile(e, 99))
    s = np.abs(x).sum(1)
    pk = np.array([max(p - 25, 0) + int(np.argmax(s[max(p - 25, 0):p + 26])) for p in pk], int)
    out = []
    rr = np.diff(pk) / FS5
    if len(rr) >= 2:
        d = np.diff(rr); med = np.median(rr)
        out += [len(pk), 60 / rr.mean(), 60 / med, rr.std() / rr.mean(), np.sqrt((d ** 2).mean()),
                (np.abs(d) > 0.05).mean(), (np.abs(d) > 0.02).mean(), np.median(np.abs(d)) / med,
                np.median(np.abs(rr - med)) / med, rr.max() / rr.min(), (rr.max() - rr.min()) / med]
    else:
        out += [len(pk)] + [np.nan] * 10
    good = [p for p in pk if p - PRE5 >= 0 and p + POST5 <= len(x)]
    nf = 8 + 2 * 2 + 6 * 6 + 2 + 3 + 2 * 2 + 2  # what follows the 11 rhythm features
    if len(good) < 2:
        return np.array(out + [np.nan] * nf, np.float32)
    beats = np.stack([x[p - PRE5:p + POST5] for p in good])
    tpl = np.median(beats, 0)
    tpl = tpl - tpl[:10].mean(0)
    D = np.sqrt((np.diff(tpl, axis=0) ** 2).sum(1))
    R = PRE5
    m = D[R - 60:R + 80].max() + 1e-9
    low = D < 0.12 * m
    on = R - 60
    for i in range(R, R - 60, -1):
        if low[i - 4:i].all():
            on = i; break
    off = R + 100
    for i in range(R, R + 100):
        if low[i:i + 4].all():
            off = i; break
    qrs = (off - on) * 2.0
    low5 = D < 0.05 * m
    on5 = next((i for i in range(R, R - 75, -1) if low5[i - 4:i].all()), R - 75)
    off5 = next((i for i in range(R, R + 110) if low5[i:i + 4].all()), R + 110)
    # P wave: largest deflection 40-280 ms before QRS onset, after removing the line between the ends
    a, b = max(on - 140, 0), max(on - 20, 1)
    pf = []
    for lead in (1, 6):
        seg = tpl[a:b, lead]
        seg = seg - np.linspace(seg[0], seg[-1], len(seg))
        i = int(np.argmax(np.abs(seg)))
        pf += [seg[i], (on - (a + i)) * 2.0]
    pv = np.sqrt((tpl[a:b] - np.linspace(tpl[a], tpl[b - 1], b - a)) ** 2).sum(1)
    ip = int(np.argmax(pv))
    p_amp_all, p_lag_all = pv[ip], (on - (a + ip)) * 2.0
    # beat-to-beat consistency of the P-wave window (no consistent P wave in atrial fibrillation)
    ref = tpl[a:b, [1, 6]].ravel(); ref = ref - ref.mean()
    cs = []
    for bt in beats:
        v = bt[a:b, [1, 6]].ravel(); v = v - v.mean()
        cs.append(float(v @ ref / (np.linalg.norm(v) * np.linalg.norm(ref) + 1e-9)))
    out += [qrs, on * 2.0, off * 2.0, p_amp_all, p_lag_all, float(np.median(cs)), (off5 - on5) * 2.0, (R - on5) * 2.0]
    out += pf[:2] + pf[2:]
    # QRS morphology in I, aVL, V1, V2, V5, V6: initial and terminal 40 ms, extremes, area
    for lead in (0, 4, 6, 7, 10, 11):
        q = tpl[on:off, lead] if off > on else tpl[R - 10:R + 10, lead]
        out += [q[:20].mean(), q[-20:].mean(), q.max(), q.min(), q.sum() / FS5, int(np.argmax(q)) * 2.0]
    v1 = tpl[on:off, 6] if off > on else tpl[R - 10:R + 10, 6]
    pks, _ = find_peaks(v1, height=0.1, prominence=0.05)
    area_i, area_avf = tpl[on:off, 0].sum(), tpl[on:off, 5].sum()
    out += [len(pks), np.degrees(np.arctan2(area_avf, area_i))]
    # pacing spikes: steep 2 ms steps, and how many sit just before a QRS onset
    h = np.abs(np.diff(raw, axis=0)).max(1)
    thr = max(8 * np.median(h) + 0.05, 0.25)
    spikes = np.flatnonzero(h > thr)
    events = spikes[np.insert(np.diff(spikes) > 10, 0, True)] if len(spikes) else spikes
    paced = sum(1 for p in good if np.any((events >= p - PRE5 + on - 60) & (events <= p - PRE5 + on + 5)))
    out += [len(events), paced / len(good), float(h.max())]
    # atrial activity after cancelling the median beat (QRST) in II and V1: f-wave and flutter-wave power
    res = x.copy()
    for p in good:
        res[p - PRE5:p + POST5] -= tpl
    covered = np.zeros(len(x), bool)
    for p in good:
        covered[p - PRE5:p + POST5] = True
    for lead in (1, 6):
        r = sosfiltfilt(SOS_AF5, res[:, lead])[covered]
        if len(r) < 500:
            out += [np.nan, np.nan]; continue
        F = np.abs(np.fft.rfft(r * np.hanning(len(r)))) ** 2
        f = np.fft.rfftfreq(len(r), 1 / FS5)
        band = (f >= 3.5) & (f <= 9)
        out += [F[band].sum() / (F[(f >= 1) & (f <= 30)].sum() + 1e-12), F[band].max() / (F[band].mean() + 1e-12)]
    out += [float(np.std(res[covered][:, 1])), float(np.std(res[covered][:, 6]))]
    assert len(out) == 11 + nf, len(out)
    return np.array(out, np.float32)


def load(path, extra=False):
    x500 = wfdb.rdsamp(path)[0].astype(np.float32)
    x500 = np.nan_to_num(x500)
    x100 = resample_poly(x500, 1, 5, axis=0).astype(np.float32)
    f = features(x100, x500)
    if extra:
        f = np.concatenate([f, features500(x500)])
    return x100, f


def _load_extra(path):
    return load(path, True)


def load_all(paths, extra=False, jobs=4):
    with ProcessPoolExecutor(jobs) as ex:
        res = list(ex.map(_load_extra if extra else load, paths, chunksize=64))
    return np.stack([r[0] for r in res]), np.stack([r[1] for r in res])


def rule_labels(task, scp_codes, statements):
    names = LABELS[task]
    if task == "superclass":
        diag = statements[statements.diagnostic == 1.0]
        def lab(d):
            s = {diag.loc[c, "diagnostic_class"] for c, v in d.items() if c in diag.index and v > 50}
            return [int(n in s) for n in names]
    else:
        rhythm = {n: statements.loc[n, "rhythm"] == 1.0 for n in names}
        def lab(d):
            return [int(n in d and (rhythm[n] or d[n] > 50)) for n in names]
    return np.array([lab(ast.literal_eval(s)) for s in scp_codes], np.float32)


def best_threshold(p, y):
    best = (0.5, -1.0)
    for t in np.linspace(0.02, 0.95, 94):
        pr = p >= t
        tp = float((pr & (y == 1)).sum())
        fp = float((pr & (y == 0)).sum())
        fn = float((~pr & (y == 1)).sum())
        f = 2 * tp / max(2 * tp + fp + fn, 1.0)
        if f > best[1]:
            best = (float(t), f)
    return best


def fit_gbm(Xtr, Ytr, Xva, Yva, Xte, refit=False):
    """One LightGBM per label, early-stopped on the validation patients; with refit, retrained on
    training + validation patients at the early-stopped size for the test predictions (validation
    scores stay out-of-sample)."""
    import lightgbm as lgb
    # LightGBM 4.7 deprecates eval_set in favour of eval_X/eval_y; the old argument still works.
    warnings.filterwarnings("ignore", category=lgb.basic.LGBMDeprecationWarning)
    Pva = np.zeros_like(Yva); Pte = np.zeros((len(Xte), Ytr.shape[1]), np.float32)
    Xall, Yall = np.concatenate([Xtr, Xva]), np.concatenate([Ytr, Yva])
    kw = dict(learning_rate=0.03, num_leaves=31, subsample=0.8, subsample_freq=1, colsample_bytree=0.5,
              min_child_samples=10, n_jobs=4, verbose=-1)
    for j in range(Ytr.shape[1]):
        m = lgb.LGBMClassifier(n_estimators=2000, **kw)
        m.fit(Xtr, Ytr[:, j], eval_set=[(Xva, Yva[:, j])], callbacks=[lgb.early_stopping(100, verbose=False)])
        Pva[:, j] = m.predict_proba(Xva)[:, 1]
        if refit:
            size = max(int((m.best_iteration_ or 100) * 1.15), 20)
            m = lgb.LGBMClassifier(n_estimators=size, **kw).fit(Xall, Yall[:, j])
        Pte[:, j] = m.predict_proba(Xte)[:, 1]
    return Pva, Pte


def fit_cnn(Xtr, Ytr, Xva, Xte, epochs, log, seed=0):
    import torch
    import torch.nn as nn
    torch.set_num_threads(4); torch.manual_seed(seed)
    rng = np.random.RandomState(seed)
    mu = Xtr.mean((0, 1), keepdims=True); sd = Xtr.std((0, 1), keepdims=True) + 1e-6
    prep = lambda Z: np.ascontiguousarray(((Z - mu) / sd).transpose(0, 2, 1), dtype=np.float32)
    Xtr, Xva, Xte = prep(Xtr), prep(Xva), prep(Xte)

    class Block(nn.Module):
        def __init__(s, ci, co, st):
            super().__init__()
            s.c1 = nn.Conv1d(ci, co, 9, st, 4, bias=False); s.b1 = nn.BatchNorm1d(co)
            s.c2 = nn.Conv1d(co, co, 9, 1, 4, bias=False); s.b2 = nn.BatchNorm1d(co)
            s.sk = (nn.Sequential() if (ci == co and st == 1)
                    else nn.Sequential(nn.Conv1d(ci, co, 1, st, bias=False), nn.BatchNorm1d(co)))
        def forward(s, x):
            return torch.relu(s.b2(s.c2(torch.relu(s.b1(s.c1(x))))) + s.sk(x))

    net = nn.Sequential(nn.Conv1d(12, 64, 15, 2, 7, bias=False), nn.BatchNorm1d(64), nn.ReLU(),
                        Block(64, 64, 1), Block(64, 64, 2), Block(64, 128, 1),
                        Block(128, 128, 2), Block(128, 128, 2),
                        nn.AdaptiveAvgPool1d(1), nn.Flatten(), nn.Dropout(0.2), nn.Linear(128, Ytr.shape[1]))
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-2)
    bs = 128; steps = epochs * ((len(Xtr) + bs - 1) // bs)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 3e-3, total_steps=steps)
    lossf = nn.BCEWithLogitsLoss()
    t0 = time.time()
    for ep in range(epochs):
        net.train(); order = rng.permutation(len(Xtr)); tot = 0.0
        for i in range(0, len(order), bs):
            b = order[i:i + bs]
            xb = torch.from_numpy(Xtr[b]); yb = torch.from_numpy(Ytr[b])
            xb = torch.roll(xb, int(rng.randint(-50, 51)), 2) * float(rng.uniform(0.9, 1.1))
            opt.zero_grad(); loss = lossf(net(xb), yb); loss.backward(); opt.step(); sched.step()
            tot += float(loss.detach()) * len(b)
        log(f"cnn seed {seed} epoch {ep + 1}/{epochs} loss {tot / len(Xtr):.4f} {time.time() - t0:.0f} s")

    def predict(Z):
        net.eval(); out = []
        with torch.no_grad():
            for i in range(0, len(Z), 512):
                out.append(torch.sigmoid(net(torch.from_numpy(Z[i:i + 512]))).numpy())
        return np.concatenate(out)
    return predict(Xva), predict(Xte)


def write_csv(path, ids, names, P):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["ecg_id", *names])
        for i, r in zip(ids, P.astype(int)):
            w.writerow([i, *r.tolist()])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=sorted(LABELS)); ap.add_argument("base"); ap.add_argument("out")
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--extra500", action="store_true", help="add the 500 Hz interval/morphology features")
    ap.add_argument("--gbm-refit", action="store_true", help="refit each LightGBM on all training patients")
    ap.add_argument("--weight-search", action="store_true", help="choose the GBM weight on the held-out patients")
    ap.add_argument("--parts"); ap.add_argument("--cache")
    a = ap.parse_args()
    t0 = time.time()
    log = lambda m: print(f"[{time.time() - t0:7.0f} s] {m}", flush=True)
    names = LABELS[a.task]
    inp = os.path.join(a.base, "input"); tr = os.path.join(inp, "training")
    db = pd.read_csv(os.path.join(tr, "ptbxl_database.csv"), index_col="ecg_id")
    st = pd.read_csv(os.path.join(tr, "scp_statements.csv"), index_col=0)
    with open(os.path.join(inp, "template_output.csv"), newline="") as f:
        assert next(csv.reader(f)) == ["ecg_id", *names]
    Y = rule_labels(a.task, db.scp_codes, st)
    ids = [r["ecg_id"] for r in csv.DictReader(open(os.path.join(inp, "record_ids.csv"), newline=""))]
    positives = dict(zip(names, Y.sum(0).astype(int).tolist()))
    log(f"{len(db)} training records, {len(ids)} test records; positives {json.dumps(positives)}")
    X100, F = load_all([os.path.join(tr, p) for p in db.filename_hr], a.extra500)
    T100, FT = load_all([os.path.join(inp, "records", f"ecg_{i}") for i in ids], a.extra500)
    log(f"loaded and featurised: train {X100.shape} {F.shape}, test {T100.shape}")
    pats = db.patient_id.values
    up = np.unique(pats)
    val_pats = set(np.random.RandomState(0).choice(up, int(0.15 * len(up)), replace=False))
    va = np.array([p in val_pats for p in pats]); trn = ~va
    Gva, Gte = fit_gbm(F[trn], Y[trn], F[va], Y[va], FT, a.gbm_refit)
    log("GBM fitted")
    Cva, Cte = fit_cnn(X100[trn], Y[trn], X100[va], T100, a.epochs, log)
    if a.cache:
        os.makedirs(a.cache, exist_ok=True)
        np.savez_compressed(os.path.join(a.cache, "probs.npz"), yva=Y[va], ids=np.array(ids),
                            gbm_va=Gva, gbm_te=Gte, cnn_va=Cva, cnn_te=Cte)
    w = 0.5
    if a.weight_search:
        scores = []
        for cand in (0.4, 0.5, 0.6, 0.67, 0.75, 0.85):
            Pva = cand * Gva + (1 - cand) * Cva
            scores.append(np.mean([best_threshold(Pva[:, j], Y[va][:, j])[1] for j in range(len(names))]))
        w = (0.4, 0.5, 0.6, 0.67, 0.75, 0.85)[int(np.argmax(scores))]
        log(f"GBM weight {w} (held-out macro F1 by weight: {[round(float(v), 4) for v in scores]})")
    summary = {"gbm_weight": w}
    final = None
    models = {"gbm": (Gva, Gte), "cnn": (Cva, Cte), "ensemble": (w * Gva + (1 - w) * Cva, w * Gte + (1 - w) * Cte)}
    for name, (Pva, Pte) in models.items():
        thr, fv = zip(*[best_threshold(Pva[:, j], Y[va][:, j]) for j in range(len(names))])
        pred = Pte >= np.array(thr)
        summary[name] = {"val_macro_f1": round(float(np.mean(fv)), 4),
                         "thresholds": dict(zip(names, [round(t, 2) for t in thr])),
                         "val_f1": dict(zip(names, [round(v, 3) for v in fv]))}
        if a.parts:
            write_csv(os.path.join(a.parts, f"{name}.csv"), ids, names, pred)
        if name == "ensemble":
            final = pred
    write_csv(a.out, ids, names, final)
    summary["wall_s"] = round(time.time() - t0, 1)
    log("done " + json.dumps(summary))


if __name__ == "__main__":
    sys.exit(main())
