"""A second, independent implementation of input/problem_spec.md (from the independent review).

It differs from the reference solution where the specification leaves room: the phase factor
exp(i q.R) (the cell-periodic gauge, same frequencies), reciprocal vectors from inv(A).T,
neighbour shells found by distance, the 1D chain from the product of its roots (numerically
stable), the path built point by point, and its own triangle CDF. It must score like the
reference solution.
"""

import json
from pathlib import Path

import numpy as np

OUT = Path("/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output")
s3 = np.sqrt(3.0)
A = np.array([[1.0, 0.0], [0.5, s3 / 2]])          # rows a1, a2
B = 2 * np.pi * np.linalg.inv(A).T                   # rows b1, b2: b_i . a_j = 2 pi delta_ij
tau = np.array([[0.0, 0.0], [0.5, s3 / 6]])
mass = np.array([1.0, 1.7])
kshell = [1.0, 0.37, 0.12]

cand = []
for al in range(2):
    for be in range(2):
        for i in range(-6, 7):
            for j in range(-6, 7):
                R = i * A[0] + j * A[1]
                d = R + tau[be] - tau[al]
                r = np.hypot(*d)
                if r > 1e-9:
                    cand.append((al, be, R, d, r))
shell_r = np.unique(np.round([c[4] for c in cand], 9))[:3]
bonds = []
for al, be, R, d, r in cand:
    sh = np.where(np.abs(shell_r - r) < 1e-7)[0]
    if len(sh):
        bonds.append((al, be, R, d, kshell[sh[0]]))


def dynmat(q):
    q = np.atleast_2d(q)
    D = np.zeros((len(q), 4, 4), complex)
    for al, be, R, d, k in bonds:
        e = d / np.hypot(*d)
        P = -k * np.outer(e, e)
        D[:, 2*al:2*al+2, 2*al:2*al+2] -= P[None] / mass[al]      # acoustic sum rule
        D[:, 2*al:2*al+2, 2*be:2*be+2] += (P[None] * np.exp(1j * (q @ R))[:, None, None]
                                           / np.sqrt(mass[al] * mass[be]))
    return D


def freqs(q):
    lam = np.linalg.eigvalsh(dynmat(q))
    lam[np.abs(lam) < 1e-10] = 0.0
    return np.sqrt(np.maximum(lam, 0.0)), lam


# Tier 1: omega_-^2 = (product of roots) / omega_+^2.
k, m1, m2 = 1.0, 1.0, 1.7
q1 = np.linspace(0.0, np.pi, 101)
ssum = 1 / m1 + 1 / m2
wp2 = k * ssum + k * np.sqrt(ssum**2 - 4 * np.sin(q1 / 2)**2 / (m1 * m2))
wm2 = 4 * k * k * np.sin(q1 / 2)**2 / (m1 * m2) / wp2
t1 = dict(q_points=q1, omega_acoustic=np.sqrt(wm2), omega_optical=np.sqrt(wp2))

# Tier 2.
G = np.zeros(2); M = B[0] / 2; K = (2 * B[0] + B[1]) / 3
pts, dists, off = [], [], 0.0
for P0, P1, n, den in [(G, M, 80, 80), (M, K, 60, 60), (K, G, 60, 59)]:
    L = np.hypot(*(P1 - P0))
    for i in range(n):
        pts.append(P0 + (P1 - P0) * i / den)
        dists.append(off + L * i / den)
    off += L
path = np.array(pts)
fp, lp = freqs(path)

# Tier 3.
N = 100
n1, n2 = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
grid = (n1[..., None] * B[0] + n2[..., None] * B[1]) / N
fg = freqs(grid.reshape(-1, 2))[0].reshape(N, N, 4)
wmax = np.ceil(fg.max() * 10 - 1e-12) / 10
edges = np.linspace(0, wmax, 501)
width = edges[1] - edges[0]
cen = 0.5 * (edges[1:] + edges[:-1])

f00 = fg; f10 = np.roll(fg, -1, 0); f01 = np.roll(fg, -1, 1); f11 = np.roll(f10, -1, 1)
E = np.sort(np.concatenate([t.reshape(-1, 3) for t in
                            (np.stack([f00, f10, f11], -1), np.stack([f00, f11, f01], -1))]), axis=1)


def cdf(E, x):
    e1, e2, e3 = E[:, :1], E[:, 1:2], E[:, 2:]
    x = x[None]
    out = np.zeros((len(E), x.shape[1]))
    d21, d31, d32 = e2 - e1, e3 - e1, e3 - e2
    with np.errstate(divide="ignore", invalid="ignore"):
        lo = (x - e1)**2 / (d21 * d31)
        hi = 1 - (e3 - x)**2 / (d31 * d32)
    out = np.where((x > e1) & (x <= e2) & (d21 > 0), lo, out)
    out = np.where((x > e2) & (x < e3), hi, out)
    out = np.where(x >= e3, 1.0, out)
    return np.where((x > e1) & (d31 == 0), 1.0, out)    # a point mass


acc = np.zeros(len(edges))
for s in range(0, len(E), 4000):
    acc += cdf(E[s:s + 4000], edges).sum(0)
dos = np.diff(acc) / (len(E) / 4) / width

T = np.logspace(-2, 2, 20)
En, Cv, Fe = [], [], []
for t in T:
    x = cen / t
    En.append(np.sum(dos * cen * (0.5 + 1 / np.expm1(x))) * width)
    Cv.append(np.sum(dos * x**2 * np.exp(-x) / np.expm1(-x)**2) * width)
    Fe.append(np.sum(dos * (cen / 2 + t * np.log(-np.expm1(-x)))) * width)

np.savez(OUT / "diatomic_1d.npz", **t1)
np.savez(OUT / "dispersion_2d.npz", q_points=path, q_distance=np.array(dists), frequencies=fp)
np.savez(OUT / "dos.npz", omega_bins=cen, dos=dos)
np.savez(OUT / "thermodynamics.npz", temperatures=T, energy=np.array(En),
         heat_capacity=np.array(Cv), free_energy=np.array(Fe))
nz = fp[fp > 1e-6]
res = {"tier1": {"optical_frequency_at_gamma": float(t1["omega_optical"][0]),
                 "max_acoustic_at_gamma": float(t1["omega_acoustic"][0]), "num_q_points": 101},
       "tier2": {"num_q_points": 200, "num_branches": 4, "freq_range": [float(nz.min()), float(fp.max())],
                 "negative_eigenvalue_count": int((lp < -1e-10).sum()),
                 "acoustic_at_gamma": [float(fp[0, 0]), float(fp[0, 1])]},
       "tier3": {"omega_max": float(wmax), "dos_integral": float(dos.sum() * width),
                 "cv_high_T": float(Cv[-1]), "cv_low_T": float(Cv[0]), "num_temperatures": 20,
                 "q_grid_size": [N, N]}}
(OUT / "results.json").write_text(json.dumps(res, indent=1))
