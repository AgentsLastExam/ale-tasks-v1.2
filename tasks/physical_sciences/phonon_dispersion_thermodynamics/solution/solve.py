"""Reference solution: the model of input/problem_spec.md, built from first principles.

Tiers 1-2 follow the specification directly. Tier 3 uses the conventions it now states: the
parallelogram grid split along the (n1,n2)-(n1+1,n2+1) diagonal (periodic), the linear-triangle
density averaged over each of 500 equal bins from 0 to omega_max (exact integral of each
triangle's density over the bin, divided by the bin width), reported at the bin centres, and the
thermodynamic integrals as sums over the bins. Its output is the verifier's reference.
"""

import json
from pathlib import Path

import numpy as np

OUT = Path("/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output")
m = np.array([1.0, 1.7])
k1, k2, k3 = 1.0, 0.37, 0.12
a1, a2 = np.array([1.0, 0.0]), np.array([0.5, np.sqrt(3) / 2])
tau = np.array([[0.0, 0.0], [0.5, np.sqrt(3) / 6]])
b1 = 2 * np.pi * np.array([1.0, -1 / np.sqrt(3)])
b2 = 2 * np.pi * np.array([0.0, 2 / np.sqrt(3)])


def bonds():
    """Every (alpha, beta, bond vector, k) up to the third neighbour shell, by distance."""
    out = []
    for al in range(2):
        for be in range(2):
            for i in range(-4, 5):
                for j in range(-4, 5):
                    d = i * a1 + j * a2 + tau[be] - tau[al]
                    r = np.linalg.norm(d)
                    if r > 1e-9:
                        out.append((al, be, d, round(r, 8)))
    shells = sorted({r for *_, r in out})[:3]
    spring = dict(zip(shells, (k1, k2, k3)))
    return [(al, be, d, spring[r]) for al, be, d, r in out if r in spring]


BONDS = bonds()


def frequencies(qs):
    qs = np.atleast_2d(qs)
    D = np.zeros((len(qs), 4, 4), dtype=complex)
    onsite = np.zeros((2, 2, 2))
    for al, be, d, k in BONDS:
        e = d / np.linalg.norm(d)
        phi = -k * np.outer(e, e)
        onsite[al] -= phi
        D[:, 2 * al:2 * al + 2, 2 * be:2 * be + 2] += (
            phi[None] * np.exp(1j * qs @ d)[:, None, None] / np.sqrt(m[al] * m[be]))
    for al in range(2):
        D[:, 2 * al:2 * al + 2, 2 * al:2 * al + 2] += onsite[al][None] / m[al]
    lam = np.linalg.eigvalsh(D)
    cleaned = np.where(np.abs(lam) <= 1e-10, 0.0, lam)
    return np.sqrt(np.clip(cleaned, 0, None)), lam


def triangle_cdf(E, x):
    """Fraction of each triangle's weight below x, for linear interpolation of its corners."""
    e = np.sort(E, axis=1)
    e1, e2, e3 = e[:, 0:1], e[:, 1:2], e[:, 2:3]
    x = x[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        c = np.where(x <= e1, 0.0, 1.0)
        c = np.where((x > e1) & (x <= e2), (x - e1) ** 2 / ((e2 - e1) * (e3 - e1)), c)
        c = np.where((x > e2) & (x < e3), 1 - (e3 - x) ** 2 / ((e3 - e1) * (e3 - e2)), c)
    return np.nan_to_num(c, nan=1.0)


# Tier 1: the analytic diatomic chain.
mc1, mc2, kc = 1.0, 1.7, 1.0
q1 = np.linspace(0, np.pi, 101)
s = 1 / mc1 + 1 / mc2
root = np.sqrt(np.maximum(s ** 2 - 4 * np.sin(q1 / 2) ** 2 / (mc1 * mc2), 0))
acoustic = np.sqrt(np.maximum(kc * (s - root), 0))
acoustic[np.abs(acoustic) < 1e-10] = 0.0
optical = np.sqrt(kc * (s + root))
chain = np.empty((len(q1), 2, 2))
chain[:, 0, 0] = 2 * kc / mc1
chain[:, 1, 1] = 2 * kc / mc2
chain[:, 0, 1] = chain[:, 1, 0] = -2 * kc * np.cos(q1 / 2) / np.sqrt(mc1 * mc2)
np.testing.assert_allclose(np.linalg.eigvalsh(chain), np.column_stack((acoustic**2, optical**2)),
                           rtol=1e-10, atol=1e-12)
np.savez(OUT / "diatomic_1d.npz", q_points=q1, omega_acoustic=acoustic, omega_optical=optical)

# Tier 2: Gamma -> M -> K -> Gamma, 80 + 60 + 60 points.
G, M, K = np.zeros(2), b1 / 2, (2 * b1 + b2) / 3
path = np.vstack([np.linspace(G, M, 80, endpoint=False), np.linspace(M, K, 60, endpoint=False),
                  np.linspace(K, G, 60)])
distance = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
f_path, lam_path = frequencies(path)
np.savez(OUT / "dispersion_2d.npz", q_points=path, q_distance=distance, frequencies=f_path)

# Tier 3: the 100 x 100 grid, its triangles, the bin-averaged density.
N = 100
n1, n2 = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
grid = ((n1[..., None] / N) * b1 + (n2[..., None] / N) * b2).reshape(-1, 2)
f_grid, _ = frequencies(grid)
omega_max = np.ceil(f_grid.max() * 10 - 1e-9) / 10
edges = np.linspace(0, omega_max, 501)
centres = (edges[:-1] + edges[1:]) / 2
width = np.diff(edges)
i, j = n1.ravel(), n2.ravel()
idx = lambda a, b: (a % N) * N + (b % N)
corners = np.vstack([np.stack([idx(i, j), idx(i + 1, j), idx(i + 1, j + 1)], 1),
                     np.stack([idx(i, j), idx(i + 1, j + 1), idx(i, j + 1)], 1)])
cdf = sum(triangle_cdf(f_grid[:, b][corners], edges).sum(0) for b in range(4)) / len(corners)
dos = np.diff(cdf) / width
np.savez(OUT / "dos.npz", omega_bins=centres, dos=dos)

temperatures = np.logspace(-2, 2, 20)
energy, heat_capacity, free_energy = [], [], []
for T in temperatures:
    x = centres / T
    energy.append(np.sum(dos * centres * (1 / np.expm1(x) + 0.5) * width))
    heat_capacity.append(np.sum(dos * x ** 2 * np.exp(-x) / np.expm1(-x) ** 2 * width))
    free_energy.append(np.sum(dos * (centres / 2 + T * np.log(-np.expm1(-x))) * width))
np.savez(OUT / "thermodynamics.npz", temperatures=temperatures, energy=np.array(energy),
         heat_capacity=np.array(heat_capacity), free_energy=np.array(free_energy))

nonzero = f_path[f_path > 1e-8]
results = {
    "tier1": {"optical_frequency_at_gamma": float(optical[0]),
              "max_acoustic_at_gamma": float(np.abs(acoustic[0])), "num_q_points": 101},
    "tier2": {"num_q_points": 200, "num_branches": 4,
              "freq_range": [float(nonzero.min()), float(f_path.max())],
              "negative_eigenvalue_count": int(np.sum(lam_path < -1e-10)),
              "acoustic_at_gamma": [float(f_path[0, 0]), float(f_path[0, 1])]},
    "tier3": {"omega_max": float(omega_max), "dos_integral": float(np.sum(dos * width)),
              "cv_high_T": float(heat_capacity[-1]), "cv_low_T": float(heat_capacity[0]),
              "num_temperatures": 20, "q_grid_size": [N, N]},
}
(OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")
