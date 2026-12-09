"""A rule-only rhythm/conduction reader with no training: textbook criteria on heart rate, RR
regularity, P waves, QRS duration, V1 morphology, frontal axis and pacing spikes, measured on each
test record at 500 Hz. It reads no label of any kind.

usage: rules.py <task variant dir> <predictions.csv>
"""
import csv, os, sys
import numpy as np, wfdb
from scipy.signal import butter, find_peaks, sosfiltfilt

NAMES = ["SR", "STACH", "SBRAD", "SARRH", "AFIB", "AFLT", "PACE", "CLBBB", "CRBBB", "LAFB", "1AVB", "IRBBB", "NORM"]
FS = 500
HP = butter(2, 0.5, "highpass", fs=FS, output="sos")
BP = butter(2, [5, 25], "bandpass", fs=FS, output="sos")


def measure(raw):
    x = sosfiltfilt(HP, raw, axis=0)
    e = np.convolve(np.abs(np.diff(sosfiltfilt(BP, x, axis=0), axis=0)).sum(1), np.ones(20) / 20, mode="same")
    pk, _ = find_peaks(e, distance=125, height=0.3 * np.percentile(e, 99))
    s = np.abs(x).sum(1)
    pk = np.array([max(p - 25, 0) + int(np.argmax(s[max(p - 25, 0):p + 26])) for p in pk], int)
    m = {"hr": np.nan, "irr": np.nan, "cv": np.nan, "qrs": np.nan, "pr": np.nan, "pcons": np.nan,
         "v1term": np.nan, "v1rprime": 0, "axis": np.nan, "spikes": 0}
    rr = np.diff(pk) / FS
    if len(rr) >= 2:
        m["hr"] = 60 / np.median(rr); m["cv"] = rr.std() / rr.mean()
        m["irr"] = np.median(np.abs(np.diff(rr))) / np.median(rr)
    good = [p for p in pk if p >= 200 and p + 250 <= len(x)]
    h = np.abs(raw[2:] - 2 * raw[1:-1] + raw[:-2]).max(1)  # pacing spikes: 1-2 sample wide kinks
    sp = np.flatnonzero(h > max(1.0, 20 * np.median(h)))
    m["spikes"] = int(len(sp[np.insert(np.diff(sp) > 10, 0, True)])) if len(sp) else 0
    if len(good) < 2:
        return m
    beats = np.stack([x[p - 200:p + 250] for p in good]); tpl = np.median(beats, 0); tpl -= tpl[:10].mean(0)
    D = np.sqrt((np.diff(tpl, axis=0) ** 2).sum(1)); R = 200; low = D < 0.05 * (D[R - 60:R + 80].max() + 1e-9)
    on = next((i for i in range(R, R - 75, -1) if low[i - 4:i].all()), R - 75)
    off = next((i for i in range(R, R + 110) if low[i:i + 4].all()), R + 110)
    m["qrs"] = (off - on) * 2.0
    a, b = max(on - 140, 0), max(on - 20, 1)
    seg = tpl[a:b, 1] - np.linspace(tpl[a, 1], tpl[b - 1, 1], b - a)
    i = int(np.argmax(np.abs(seg))); m["pr"] = (on - (a + i)) * 2.0 + 40.0  # P peak to QRS onset, plus half a P wave
    ref = tpl[a:b, 1] - tpl[a:b, 1].mean()
    m["pcons"] = float(np.median([(v - v.mean()) @ ref / (np.linalg.norm(v - v.mean()) * np.linalg.norm(ref) + 1e-9)
                                  for v in beats[:, a:b, 1]])) if np.abs(seg).max() > 0.04 else 0.0
    v1 = tpl[on:off, 6]
    m["v1term"] = float(v1[-20:].mean()) if len(v1) >= 20 else np.nan
    m["v1rprime"] = int(len(find_peaks(v1, height=0.1, prominence=0.05)[0]) >= 2) if len(v1) else 0
    m["axis"] = float(np.degrees(np.arctan2(tpl[on:off, 5].sum(), tpl[on:off, 0].sum())))
    return m


def rules(m):
    y = dict.fromkeys(NAMES, 0)
    paced = m["spikes"] >= 3
    af = (m["irr"] > 0.10 if m["irr"] == m["irr"] else False) and not (m["pcons"] > 0.6)
    y["PACE"] = int(paced); y["AFIB"] = int(af and not paced)
    sinus = not paced and not af and m["pcons"] > 0.5
    hr = m["hr"]
    y["SR"] = int(sinus and 60 <= hr <= 100)
    y["STACH"] = int(sinus and hr > 100)
    y["SBRAD"] = int(sinus and hr < 60)
    y["SARRH"] = int(sinus and m["cv"] > 0.08)
    wide, qrs = m["qrs"] >= 120, m["qrs"]
    right = m["v1term"] > 0.05 or m["v1rprime"]
    if not paced:
        y["CRBBB"] = int(wide and right); y["CLBBB"] = int(wide and not right and m["v1term"] < 0)
        y["IRBBB"] = int(100 <= qrs < 120 and right)
        y["LAFB"] = int(qrs < 120 and m["axis"] < -45)
        y["1AVB"] = int(sinus and m["pr"] > 200)
    abnormal = any(y[k] for k in ("PACE", "AFIB", "CLBBB", "CRBBB", "LAFB", "1AVB", "IRBBB"))
    y["NORM"] = int(y["SR"] and not abnormal and qrs < 110 and -30 <= m["axis"] <= 90)
    return [y[k] for k in NAMES]


def main():
    base, out = sys.argv[1:3]; inp = os.path.join(base, "input")
    ids = [r["ecg_id"] for r in csv.DictReader(open(os.path.join(inp, "record_ids.csv"), newline=""))]
    with open(out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["ecg_id", *NAMES])
        for i in ids:
            raw = np.nan_to_num(wfdb.rdsamp(os.path.join(inp, "records", f"ecg_{i}"))[0].astype(np.float64))
            w.writerow([i, *rules(measure(raw))])


if __name__ == "__main__":
    main()
