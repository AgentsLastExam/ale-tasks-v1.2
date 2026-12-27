"""Reference solution: Cellpose 3 cyto3 on every frame, Hungarian matching on IoU, then division detection.

For each sequence (01, 02) every frame is segmented with the installed cyto3 model (diameter 90 px,
the cells' size in these frames, grayscale input). Labels are linked to the previous frame by the
assignment that maximises IoU, keeping pairs with IoU >= 0.1; an unmatched cell starts a new track.

Divisions: a new track N (first frame t > 0, lasting at least 3 frames) is a daughter of a cell M
of frame t-1 that was tracked for at least 3 frames, lies within 70 px of N and covers at least 30%
of N's pixels at frame t-1, when either M's label continues at t as a cell C within 100 px of N
(Hungarian kept one daughter on the mother's label: C becomes a new daughter track) or M ends at
t-1 and a second new track starts at t within 70 px of M. M then ends at t-1 and both daughters
carry P = M, the Cell Tracking Challenge convention. Spans come from the masks. On CPU with 4
threads this takes about 5-10 minutes for both sequences.
"""

import sys
from pathlib import Path

import numpy as np
import tifffile
import torch
from cellpose import models
from scipy import ndimage as ndi
from scipy.optimize import linear_sum_assignment

MAX_DIST, SIB_DIST, MIN_LIFE, MIN_OVERLAP = 70.0, 100.0, 3, 0.3

base = Path(sys.argv[1])
torch.set_num_threads(4)
model = models.Cellpose(gpu=False, model_type="cyto3")


def link(frames, min_iou=0.1):
    linked = [frames[0]]
    next_label = int(frames[0].max()) + 1
    for cur in frames[1:]:
        prev = linked[-1]
        pl = [int(x) for x in np.unique(prev) if x]
        cl = [int(x) for x in np.unique(cur) if x]
        pa = dict(zip(*np.unique(prev, return_counts=True)))
        ca = dict(zip(*np.unique(cur, return_counts=True)))
        iou = np.zeros((len(pl), len(cl)))
        both = (prev > 0) & (cur > 0)
        pairs, counts = np.unique(np.stack([prev[both], cur[both]]), axis=1, return_counts=True)
        for (p, c), n in zip(pairs.T, counts):
            iou[pl.index(p), cl.index(c)] = n / (pa[p] + ca[c] - n)
        lut = {cl[j]: pl[i] for i, j in zip(*linear_sum_assignment(-iou)) if iou[i, j] >= min_iou}
        new = np.zeros_like(cur)
        for c in cl:
            if c not in lut:
                lut[c] = next_label
                next_label += 1
            new[cur == c] = lut[c]
        linked.append(new)
    return {f: m for f, m in enumerate(linked)}


def spans_of(masks):
    sp = {}
    for f, m in masks.items():
        for label in np.unique(m):
            if label:
                b, e = sp.get(int(label), (f, f))
                sp[int(label)] = (min(b, f), max(e, f))
    return sp


def centroids(masks):
    cents = {}
    for f, m in masks.items():
        labels = [int(x) for x in np.unique(m) if x]
        for label, c in zip(labels, ndi.center_of_mass(np.ones_like(m), m, labels)):
            cents[(f, label)] = np.array(c)
    return cents


def divisions(masks):
    sp, cents = spans_of(masks), centroids(masks)
    next_label = max(sp) + 1
    parents, mothers = {}, set()
    for n in sorted(sp, key=lambda label: sp[label][0]):
        t, e_n = sp[n]
        if t == 0 or e_n - t + 1 < MIN_LIFE or n in parents:
            continue
        c_n = cents[(t, n)]
        n_pix = masks[t] == n
        near = sorted((np.linalg.norm(cents[(t - 1, int(m))] - c_n), int(m)) for m in np.unique(masks[t - 1]) if m)
        for dist, m in near:
            if dist > MAX_DIST:
                break
            b_m, e_m = sp[m]
            if m in mothers or t - b_m < MIN_LIFE or (masks[t - 1][n_pix] == m).mean() < MIN_OVERLAP:
                continue
            if e_m >= t:  # the mother's label continued into one daughter
                if np.linalg.norm(cents[(t, m)] - c_n) > SIB_DIST or e_m - t + 1 < MIN_LIFE:
                    continue
                d1 = next_label
                next_label += 1
                for f in range(t, e_m + 1):
                    masks[f][masks[f] == m] = d1
                    cents[(f, d1)] = cents.pop((f, m))
                sp[d1], sp[m] = (t, e_m), (b_m, t - 1)
                parents[d1] = parents[n] = m
                mothers.add(m)
                break
            if e_m == t - 1:  # the mother ended: a second newborn near it
                sibs = [int(s) for s in np.unique(masks[t]) if s and int(s) != n and sp[int(s)][0] == t
                        and sp[int(s)][1] - t + 1 >= MIN_LIFE and int(s) not in parents
                        and np.linalg.norm(cents[(t, int(s))] - cents[(t - 1, m)]) <= MAX_DIST]
                if sibs:
                    parents[n] = parents[sibs[0]] = m
                    mothers.add(m)
                    break
    return masks, parents


for seq in ("01", "02"):
    raw = [model.eval(tifffile.imread(base / "input" / seq / f"t{f:03d}.tif"), diameter=90, channels=[0, 0])[0]
           .astype(np.int64) for f in range(30)]
    masks, parents = divisions(link(raw))
    out = base / "output" / f"{seq}_RES"
    out.mkdir(parents=True, exist_ok=True)
    for f, m in masks.items():
        tifffile.imwrite(out / f"mask{f:03d}.tif", m.astype(np.uint16), compression="zlib")
    sp = spans_of(masks)
    (out / "res_track.txt").write_text("".join(f"{l} {b} {e} {parents.get(l, 0)}\n" for l, (b, e) in sorted(sp.items())))
    print(seq, len(sp), "tracks,", len(set(parents.values())), "divisions")
