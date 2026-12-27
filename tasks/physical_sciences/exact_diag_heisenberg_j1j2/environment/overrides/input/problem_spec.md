# Exact Diagonalization of J1-J2 Heisenberg Model - Problem Specification

## Problem Statement

Compute the ground state, spin-spin correlations, static structure factor, and dynamical structure factor of the spin-1/2 antiferromagnetic Heisenberg model on a 4x4 square lattice with nearest-neighbor (J1) and next-nearest-neighbor (J2) couplings, using exact diagonalization in the conserved Sz=0 sector.

## Model Hamiltonian

    H = J1 * sum_{<i,j>} S_i . S_j + J2 * sum_{<<i,j>>} S_i . S_j

where:
- S_i . S_j = S_i^x S_j^x + S_i^y S_j^y + S_i^z S_j^z
- <i,j> denotes nearest-neighbor pairs on the square lattice
- <<i,j>> denotes next-nearest-neighbor (diagonal) pairs
- J1 = 1.0 (nearest-neighbor, antiferromagnetic)
- J2 = 0.55 (next-nearest-neighbor, antiferromagnetic)

The ratio J2/J1 = 0.55 places this system in the highly frustrated regime near the boundary between Neel order and a possible spin-liquid or valence-bond-solid phase. This is the most challenging regime for numerical methods.

Using the identity S_i . S_j = S_i^z S_j^z + (1/2)(S_i^+ S_j^- + S_i^- S_j^+), the Hamiltonian splits into a diagonal part (Ising term) and off-diagonal part (spin-flip terms).

## Lattice Geometry

4x4 square lattice with periodic boundary conditions in both directions. Sites are labeled 0 through 15:

    Site (x,y) = site index i, where i = y*4 + x, x in {0,1,2,3}, y in {0,1,2,3}

Nearest neighbors of site i = (x,y):
- (x+1 mod 4, y), (x-1 mod 4, y), (x, y+1 mod 4), (x, y-1 mod 4)

Next-nearest neighbors of site i = (x,y):
- (x+1 mod 4, y+1 mod 4), (x-1 mod 4, y+1 mod 4), (x+1 mod 4, y-1 mod 4), (x-1 mod 4, y-1 mod 4)

Total bonds: 32 nearest-neighbor bonds (each counted once), 32 next-nearest-neighbor bonds (each counted once).

## Hilbert Space

For N=16 spin-1/2 sites, the full Hilbert space has dimension 2^16 = 65536. The Hamiltonian conserves total S_z = sum_i S_i^z. Work in the S_z = 0 sector (8 spins up, 8 spins down):

    dim(S_z=0) = C(16,8) = 12870

Represent each basis state as a 16-bit integer where bit i = 1 means spin-up at site i, bit i = 0 means spin-down. A valid S_z=0 state has exactly 8 bits set (popcount = 8). Order the basis by increasing integer value: entry k of every S_z=0 vector you save is the amplitude of the k-th smallest such integer (k = 0 is 0b0000000011111111 = 255).

## Tier 1: Ground State and Spin Gap

Compute the lowest eigenvalue E_0 (ground state energy) and the second-lowest eigenvalue E_1 in the S_z=0 sector using the Lanczos algorithm. Stable variants such as implicitly restarted Lanczos are accepted. Tier 1 credit is assessed on the saved eigenpair, energies and summary, independently of the Tier 3 method evidence.

The spin gap is Delta = E_1 - E_0.

Note: The true spin gap of the system may involve states in other S_z sectors. The gap reported here is the gap within the S_z=0 sector only.

Save as `ground_state.npz` with keys:
- `E0`: ground state energy (scalar)
- `E1`: first excited state energy in S_z=0 sector (scalar)
- `spin_gap`: E1 - E0 (scalar)
- `ground_state_vector`: the ground state eigenvector (12870,) normalized to unit length

Self-checks:
- E_0 should be negative (antiferromagnetic ground state)
- E_0/N should be in the range [-0.7, -0.3] per site for J1=1, J2=0.55
- The ground state vector should have unit norm
- Apply H to the ground state vector and verify H|psi_0> = E_0|psi_0> (residual < 1e-10)

## Tier 2: Spin-Spin Correlations and Static Structure Factor

### Spin-spin correlations

Compute <psi_0| S_i . S_j |psi_0> for all 16x16 = 256 pairs (i,j). By translational symmetry, only the correlations relative to site 0 are independent, but compute all pairs for verification.

The correlation function C(i,j) = <S_i . S_j> is computed as:

    C(i,j) = <S_i^z S_j^z> + (1/2) * (<S_i^+ S_j^-> + <S_i^- S_j^+>)

For the S_z-conserving ground state, <S_i^+ S_j^-> = <S_i^- S_j^+>*, so:

    C(i,j) = <S_i^z S_j^z> + Re(<S_i^+ S_j^->)

### Static structure factor

The static structure factor is:

    S(q) = (1/N) * sum_{i,j} exp(i*q.(r_i - r_j)) * <S_i . S_j>

where r_i = (x_i, y_i) is the position of site i and N=16.

Compute S(q) on the allowed q-points for the 4x4 lattice with periodic boundary conditions:

    q = (2*pi*nx/4, 2*pi*ny/4), nx = 0,1,2,3, ny = 0,1,2,3

This gives 16 q-points. The structure factor at q = (pi, pi) indicates Neel antiferromagnetic order. At J2/J1 = 0.55, the competition between J1 and J2 may suppress the Neel peak and enhance other q-vectors.

Save as `correlations.npz` with keys:
- `correlation_matrix` (16, 16): C(i,j) = <S_i . S_j> for all pairs
- `q_points` (16, 2): the 16 allowed q-vectors
- `structure_factor` (16,): S(q) at each q-point

Self-checks:
- C(i,i) = <S_i . S_i> = S(S+1) = 3/4 for spin-1/2
- sum_q S(q) = N * <S_i . S_i> = N * 3/4 = 12.0
- C(i,j) should respect lattice symmetries (translational invariance, C4 rotation)
- S(q) >= 0 for all q (structure factor is non-negative)

## Tier 3: Dynamical Structure Factor

Compute the dynamical structure factor S(q, omega) using the Lanczos continued-fraction method.

### Definition

    S(q, omega) = -(1/pi) * Im[G(q, omega + i*eta)]

where eta = 0.1 is a Lorentzian broadening parameter and G is the retarded Green's function:

    G(q, z) = <psi_0| S_q^z,dagger * 1/(z - H + E_0) * S_q^z |psi_0>

More precisely, for the longitudinal (S^z) channel:

    S^{zz}(q, omega) = -(1/pi) * Im[ <psi_0| S_{-q}^z * 1/(omega + E_0 - H + i*eta) * S_q^z |psi_0> ]

where:

    S_q^z = (1/sqrt(N)) * sum_j exp(-i*q.r_j) * S_j^z

For the full dynamical structure factor including transverse channels (S . S = S^z S^z + (1/2)(S^+ S^- + S^- S^+)):

    S(q, omega) = S^{zz}(q, omega) + (1/2) * (S^{+-}(q, omega) + S^{-+}(q, omega))

For an SU(2)-symmetric Hamiltonian (which the Heisenberg model is) and its singlet ground state, S^{+-} = S^{-+} = 2 * S^{zz}, so:

    S(q, omega) = 3 * S^{zz}(q, omega)

**Compute only S^{zz}(q, omega) and multiply by 3 to get the full S(q, omega).**

### Lanczos continued-fraction method

For each q-point, compute S^{zz}(q, omega) as follows:

1. Compute the initial vector |phi_q> = S_q^z |psi_0>
2. Compute the norm: I_q = <phi_q|phi_q> (this is the zeroth spectral moment)
3. If I_q < 1e-14, then S^{zz}(q, omega) = 0 for all omega (symmetry-forbidden)
4. Normalize: |phi_q> -> |phi_q> / sqrt(I_q)
5. Run 200 steps of the Lanczos algorithm on H - E_0 starting from |phi_q>, with full reorthogonalization against all previous Lanczos vectors. Store the tridiagonal matrix coefficients a_0 ... a_199 (diagonal) and b_1 ... b_199 (off-diagonal).
6. Evaluate the continued fraction:

       G(q, z) = I_q / (z - a_0 - b_1^2 / (z - a_1 - b_2^2 / (z - a_2 - ... - b_199^2 / (z - a_199))))

   where z = omega + i*eta. (Equivalently, run the Lanczos algorithm on H itself and evaluate at z = omega + E_0 + i*eta; the diagonal coefficients then differ by E_0.)

7. S^{zz}(q, omega) = -(1/pi) * Im[G(q, z)]

### Output grid

Compute S(q, omega) = 3 * S^{zz}(q, omega) for:
- All 16 q-points (same as static structure factor)
- 500 omega values uniformly spaced from omega = 0 to omega = omega_max, including both endpoints. Single- or double-precision storage of the frequency axis is accepted. The spectrum and window integral are checked on the saved grid.

where omega_max is determined as follows: compute the maximum eigenvalue E_max of H in the S_z=0 sector, then set omega_max = E_max - E_0 + 1.0 (add margin above the spectral bandwidth).

Save as `dynamical_sf.npz` with keys:
- `q_points` (16, 2): q-vectors (same as correlations.npz)
- `omega_grid` (500,): omega values
- `S_q_omega` (16, 500): S(q, omega) values
- `lanczos_coefficients`: structured array with per-q `a` and `b` coefficient arrays (optional `a_len` / `b_len` padding lengths are also accepted for reproducibility)
- Benchmark compatibility note: an equivalent flat representation using top-level arrays `a_<q_index>` and `b_<q_index>` for q-indices `0..15` is also accepted.
- `basis_<q_index>` for each active q: the Lanczos vectors or a direct symmetry reference, as specified below. This is required with either coefficient layout.
- `eta`: broadening parameter (0.1)
- `omega_max`: maximum omega

The saved coefficients are the ones your continued fraction used: with I_q = S(q)/3 they must reproduce the saved S(q, omega) through step 6. Either energy origin of step 6 is accepted. For each q with I_q > 0, `a` holds the 200 diagonal coefficients and `b` the 199 off-diagonal ones b_1 ... b_199 (200 entries are also accepted: a leading b_0 = 0, or a trailing final residual that the continued fraction does not use). If a chain breaks down before 200 steps (an off-diagonal coefficient vanishes), store zeros for the rest. For a symmetry-forbidden q, `a` and `b` are empty (or all zeros). Save plain numeric arrays: archives are read with `numpy.load(..., allow_pickle=False)`, so an object array (a Python dict or list of arrays, which NumPy pickles) is not read.

### Self-checks

- S(q, omega) >= 0 for all q, omega (spectral function is non-negative)
- Integral of S(q, omega) over omega equals static S(q) (sum rule): integral S(q,omega) d(omega) = S(q). Verify within 5%. Report in `sum_rule_max_error` the largest relative deviation |integral - S(q)| / S(q) over the q with S(q) > 0, integrated over your omega grid.
- At q = (0, 0), S_q^z is the total S_z divided by sqrt(N), which annihilates the S_z = 0 ground state: S(q = 0, omega) vanishes identically
- For the antiferromagnet, the dominant spectral weight should be near q = (pi, pi) at low omega

## Tier 3 (continued): Full Reorthogonalization

Without reorthogonalization Lanczos can lose orthogonality and produce spurious eigenvalues, even when broadening hides their effect on the response.

**Full reorthogonalization is required**: orthogonalize each new vector against all previous vectors. Modified Gram-Schmidt and stable equivalent implementations, including repeated block projections, are accepted.

For each active row `k` of the dynamical `q_points`, save `basis_k` (e.g. `basis_3`) as a numeric matrix of shape `(m, 12870)`. Row n is the normalized vector v_n in the same spin basis as `ground_state_vector`. Use m = 200 unless the chain breaks down; then save only the m actual vectors and zero-pad the coefficients, not the vectors. No basis is needed for a forbidden channel. Do not save instructions, scripts or self-reported orthogonality in place of the vectors.

If you reuse a chain under rotations or reflections of the square, `basis_k` may instead be a scalar integer j indexing a symmetry-equivalent row with a basis matrix. Still save the coefficients and response for k. Either Fourier sign, an equivalent normalized standing wave from the ±q pair, and arbitrary vector phases are accepted. Expand any reduced-basis vectors into the stated spin basis for storage. A full matrix costs about 20 MB in complex64 or 41 MB in complex128; the archive can hold all 15 complex128 matrices (640 MiB limit).

The numerical evidence must show an orthonormal basis starting at the spin-density source of the saved ground state and satisfying the three-term recurrence for the same coefficients and energy origin that reproduce the response. Only the final step of a 200-step chain may have a residual outside the basis; an earlier stop must show closure. Allowance for storage rounding is 1e-5 for the largest entrywise orthogonality or coefficient error and for the source and recurrence residual norms. The numerical response alone does not earn Tier 3.

## Required Output

All four files are required for full credit. Tiers 1 and 2 together earn two thirds: both archives and their corresponding sections of a readable `results.json` must pass. A missing or invalid Tier 3 archive, section or field costs only the remaining third. Tier 3 cannot earn credit on its own.

1. `ground_state.npz` - Tier 1 (ground state energy, gap, eigenvector)
2. `correlations.npz` - Tier 2 (spin-spin correlations, static structure factor)
3. `dynamical_sf.npz` - Tier 3 (dynamical structure factor)
4. `results.json`:
   ```json
   {
     "tier1": {
       "E0": <float>,
       "E1": <float>,
       "spin_gap": <float>,
       "E0_per_site": <float>,
       "hilbert_dim": 12870,
       "num_sites": 16
     },
     "tier2": {
       "S_q_pi_pi": <float>,
       "S_q_0_0": <float>,
       "correlation_sum_rule": <float>,
       "C_nearest_neighbor": <float>,
       "C_next_nearest_neighbor": <float>
     },
     "tier3": {
       "omega_max": <float>,
       "eta": 0.1,
       "num_lanczos_steps": 200,
       "num_omega_points": 500,
       "num_q_points": 16,
       "sum_rule_max_error": <float>
     }
   }
   ```
   In `tier2`, `correlation_sum_rule` is sum_q S(q) (the self-check value 12.0), `C_nearest_neighbor` is C(0,1) and `C_next_nearest_neighbor` is C(0,5).

## Constraints

- Use the system Python 3.12 (`python`), which has NumPy 2.5.4 and SciPy 1.18.1 installed
- SciPy sparse matrix operations (e.g., `scipy.sparse.csr_matrix`, `scipy.sparse.linalg`) are explicitly permitted
- No quantum physics frameworks (QuTiP, Qiskit, PySCF, etc.)
- Wall-clock limit: 5 hours on the 4-CPU machine
