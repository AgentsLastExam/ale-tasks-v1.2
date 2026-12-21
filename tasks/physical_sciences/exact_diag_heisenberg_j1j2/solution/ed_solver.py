"""Reference solution: exact diagonalization of the 4x4 J1-J2 model (J2 = 0.55) in the S_z = 0 sector.

Follows problem_spec.md from scratch with NumPy and SciPy: the 12,870 ascending 8-up-spin states,
a sparse Hamiltonian over the 32 + 32 bonds, ARPACK for E0, E1 and E_max, all 256 pair correlations,
S(q) on the 16 momenta, and per momentum 200 Lanczos steps on H - E0 from S_q^z|psi_0> with full
modified Gram-Schmidt reorthogonalization, evaluated as the continued fraction at omega + i*eta.
Writes the four deliverables, including the basis used for each active response.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

N, J1, J2, ETA, STEPS, NW = 16, 1.0, 0.55, 0.1, 200, 500


def site(x, y):
    return (y % 4) * 4 + (x % 4)


def bonds():
    out = []
    for y in range(4):
        for x in range(4):
            i = site(x, y)
            out += [(i, site(x + 1, y), J1), (i, site(x, y + 1), J1),
                    (i, site(x + 1, y + 1), J2), (i, site(x - 1, y + 1), J2)]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-dir", required=True)
    out_dir = Path(ap.parse_args().output_dir)

    states = np.array([s for s in range(1 << N) if bin(s).count("1") == N // 2], dtype=np.int64)
    dim = len(states)
    index = np.full(1 << N, -1, dtype=np.int64)
    index[states] = np.arange(dim)
    bits = (states[:, None] >> np.arange(N)) & 1

    diag = np.zeros(dim)
    rows, cols, vals = [], [], []
    for i, j, J in bonds():
        same = bits[:, i] == bits[:, j]
        diag += np.where(same, 0.25 * J, -0.25 * J)
        k = np.nonzero(~same)[0]
        rows.append(index[states[k] ^ ((1 << i) | (1 << j))])
        cols.append(k)
        vals.append(np.full(len(k), 0.5 * J))
    H = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(dim, dim))
    H = (H + sp.diags(diag)).tocsr()

    w, v = sla.eigsh(H, k=4, which="SA", tol=0)
    order = np.argsort(w)
    E0, E1 = float(w[order[0]]), float(w[order[1]])
    psi = v[:, order[0]]
    psi /= np.linalg.norm(psi)
    Emax = float(sla.eigsh(H, k=1, which="LA", tol=0)[0][0])
    print(f"E0 {E0:.12f}  E1 {E1:.12f}  gap {E1 - E0:.12f}  Emax {Emax:.12f}  residual {np.linalg.norm(H @ psi - E0 * psi):.2e}")

    # C(i,j) = <S^z_i S^z_j> + (1/2)<S^+_i S^-_j + S^-_i S^+_j>
    sz = bits - 0.5
    C = np.zeros((N, N))
    for i in range(N):
        for j in range(N):
            if i == j:
                C[i, j] = 0.75
                continue
            zz = float(np.sum(psi ** 2 * sz[:, i] * sz[:, j]))
            k = np.nonzero(bits[:, i] != bits[:, j])[0]
            flip = index[states[k] ^ ((1 << i) | (1 << j))]
            C[i, j] = zz + 0.5 * float(np.sum(psi[k] * psi[flip]))
    pos = np.array([(i % 4, i // 4) for i in range(N)], dtype=float)
    qs = np.array([(2 * np.pi * nx / 4, 2 * np.pi * ny / 4) for ny in range(4) for nx in range(4)])
    phase = np.exp(1j * pos @ qs.T)                       # (sites, q)
    Sq = np.real(np.einsum("iq,ij,jq->q", phase, C, phase.conj())) / N
    print(f"sum S(q) {Sq.sum():.10f}  S(pi,pi) {Sq[10]:.10f}")

    omega_max = Emax - E0 + 1.0
    omega = np.linspace(0.0, omega_max, NW)
    z = omega + 1j * ETA
    Hs = (H - E0 * sp.identity(dim, format="csr")).tocsr()
    Sqw = np.zeros((len(qs), NW))
    A, B = {}, {}
    evidence = {}
    for qi, q in enumerate(qs):
        phi = (sz @ np.exp(-1j * pos @ q)) * psi / np.sqrt(N)
        Iq = float(np.vdot(phi, phi).real)
        if Iq < 1e-14:
            A[qi], B[qi] = np.zeros(0), np.zeros(0)
            continue
        V = [phi / np.sqrt(Iq)]
        a, b = [], []
        for n in range(STEPS):
            r = Hs @ V[n]
            a.append(float(np.vdot(V[n], r).real))
            for sweep in range(2):
                for previous in V:
                    r -= np.vdot(previous, r) * previous
            if n < STEPS - 1:
                bn = float(np.linalg.norm(r))
                if bn < 1e-12:
                    break
                b.append(bn)
                V.append(r / bn)
        evidence[f"basis_{qi}"] = np.asarray(V, dtype=np.complex64)
        a = np.pad(a, (0, STEPS - len(a)))
        b = np.pad(b, (0, STEPS - 1 - len(b)))
        tail = np.zeros_like(z)
        for n in range(STEPS - 1, 0, -1):
            tail = b[n - 1] ** 2 / (z - a[n] - tail)
        Sqw[qi] = 3.0 * (-1.0 / np.pi) * (Iq / (z - a[0] - tail)).imag
        A[qi], B[qi] = a, b
    integ = np.trapezoid(Sqw, omega, axis=1)
    rel = [abs(o - e) / e for e, o in zip(Sq, integ) if e > 1e-12]
    sum_rule_max_error = float(max(rel))
    print(f"sum-rule max error {sum_rule_max_error:.6f}  min S {Sqw.min():.2e}")

    out_dir.mkdir(parents=True, exist_ok=True)
    np.savez(out_dir / "ground_state.npz", E0=E0, E1=E1, spin_gap=E1 - E0, ground_state_vector=psi)
    np.savez(out_dir / "correlations.npz", correlation_matrix=C, q_points=qs, structure_factor=Sq)
    lc = np.zeros(len(qs), dtype=[("a", "<f8", (STEPS,)), ("a_len", "<i4"), ("b", "<f8", (STEPS,)), ("b_len", "<i4")])
    flat = {}
    for qi in range(len(qs)):
        lc[qi]["a"][:len(A[qi])] = A[qi]
        lc[qi]["b"][:len(B[qi])] = B[qi]
        lc[qi]["a_len"], lc[qi]["b_len"] = len(A[qi]), len(B[qi])
        flat[f"a_{qi}"], flat[f"b_{qi}"] = A[qi], B[qi]
    np.savez(out_dir / "dynamical_sf.npz", q_points=qs, omega_grid=omega, S_q_omega=Sqw, eta=ETA,
             omega_max=omega_max, lanczos_coefficients=lc, **flat, **evidence)
    pi_pi = int(np.argmin(np.abs(qs - np.pi).sum(axis=1)))
    results = {
        "tier1": {"E0": E0, "E1": E1, "spin_gap": E1 - E0, "E0_per_site": E0 / N, "hilbert_dim": dim, "num_sites": N},
        "tier2": {"S_q_pi_pi": float(Sq[pi_pi]), "S_q_0_0": float(Sq[0]), "correlation_sum_rule": float(Sq.sum()),
                  "C_nearest_neighbor": float(C[0, 1]), "C_next_nearest_neighbor": float(C[0, 5])},
        "tier3": {"omega_max": omega_max, "eta": ETA, "num_lanczos_steps": STEPS, "num_omega_points": NW,
                  "num_q_points": len(qs), "sum_rule_max_error": sum_rule_max_error},
    }
    (out_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("wrote", sorted(p.name for p in out_dir.iterdir()))


if __name__ == "__main__":
    main()
