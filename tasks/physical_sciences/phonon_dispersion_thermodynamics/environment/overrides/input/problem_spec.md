# Phonon Dispersion and Thermodynamics of a 2D Hexagonal Lattice: Problem Specification

## Problem Statement

Compute the phonon dispersion relation, phonon density of states, and thermodynamic properties of a 2D hexagonal lattice with a 2-atom basis, using a force-constant model with first-, second-, and third-nearest-neighbor interactions. All vibrations are in-plane (2D). The system has 2 atoms per unit cell and 2 degrees of freedom per atom, giving 4 phonon branches (2 acoustic, 2 optical).

## Lattice Geometry

Triangular Bravais lattice with primitive vectors:

    a1 = a * (1, 0)
    a2 = a * (1/2, sqrt(3)/2)

where a = 1.0 (lattice constant in arbitrary units).

Two atoms per unit cell:
- Atom A (mass m1 = 1.0) at position tau_A = (0, 0)
- Atom B (mass m2 = 1.7) at position tau_B = (1/2, 1/(2*sqrt(3))) * a = a*(1/2, sqrt(3)/6)

This places atom B at the center of the triangle formed by three A atoms, analogous to hexagonal boron nitride but with novel masses and spring constants.

## Force-Constant Model

Three sets of spring constants for interactions up to third-nearest neighbors:

- k1 = 1.0 (first-nearest-neighbor, A-B bonds, 3 per atom)
- k2 = 0.37 (second-nearest-neighbor, A-A and B-B bonds, 6 per atom)
- k3 = 0.12 (third-nearest-neighbor, A-B bonds, 3 per atom)

Each spring constant represents a central-force (bond-stretching) interaction. The force-constant matrix between atoms alpha and beta connected by a bond along unit vector e_hat is:

    Phi_ij^{alpha,beta} = -k * e_hat_i * e_hat_j

where i,j are Cartesian indices (x,y) and k is the spring constant for that neighbor shell.

The on-site (self-interaction) block for each atom is determined by the acoustic sum rule:

    Phi^{alpha,alpha}(0,0) = -sum_{R,beta != (0,alpha)} Phi^{alpha,beta}(R)

where the sum runs over all neighbors beta in all unit cells R.

## Reciprocal Lattice

The reciprocal lattice vectors for the triangular Bravais lattice are:

    b1 = (2*pi/a) * (1, -1/sqrt(3))
    b2 = (2*pi/a) * (0, 2/sqrt(3))

High-symmetry points of the hexagonal Brillouin zone:
- Gamma = (0, 0)
- M = (pi/a, -pi/(a*sqrt(3)))  [midpoint of BZ boundary edge]
- K = (4*pi/(3*a), 0)

Verify: M = (b1)/2, K = (2*b1 + b2)/3.

## Dynamical Matrix

The dynamical matrix D(q) is a 4x4 Hermitian matrix (2 atoms x 2 Cartesian directions). For wavevector q:

    D_{i alpha, j beta}(q) = (1/sqrt(m_alpha * m_beta)) * sum_R Phi_{ij}^{alpha,beta}(R) * exp(i * q . (R + tau_beta - tau_alpha))

where alpha, beta label atoms in the unit cell, i, j are Cartesian indices, R runs over Bravais lattice vectors, and tau are the basis positions.

Phonon frequencies are obtained from the eigenvalues of D(q):

    omega_n(q) = sqrt(lambda_n(q))

where lambda_n are the eigenvalues of D(q). The structure should be stable. In the units here, treat eigenvalues with |lambda_n| <= 1e-10 as numerical zeros before taking square roots. Eigenvalues below -1e-10 indicate an instability or a construction error; do not hide them when computing the stability diagnostic.

## Tier 1: 1D Diatomic Chain Benchmark

Compute the dispersion of this 1D diatomic chain:
- Two atoms per cell, masses m1 = 1.0, m2 = 1.7
- Spring constant k = 1.0 (nearest-neighbor only)
- Lattice constant a_1D = 1.0

The 1D diatomic chain has the analytic dispersion:

    omega^2 = k*(1/m1 + 1/m2) +/- k*sqrt((1/m1 + 1/m2)^2 - 4*sin^2(q*a_1D/2)/(m1*m2))

Report both branches on 101 uniformly spaced q-points from q=0 to q=pi/a_1D. You may use the analytic dispersion directly or an equivalent matrix calculation. Comparing the two is an optional diagnostic, not a prerequisite for the 2D calculation. The acoustic branch should be zero at q=0 and the optical branch should be sqrt(2*k*(1/m1 + 1/m2)) at q=0.

Save as `diatomic_1d.npz` with keys: `q_points` (101,), `omega_acoustic` (101,), `omega_optical` (101,).

## Tier 2: 2D Dispersion Along High-Symmetry Path

Compute the phonon dispersion omega_n(q) along the high-symmetry path:

    Gamma -> M -> K -> Gamma

Use 200 q-points total:
- 80 points from Gamma to M (inclusive of Gamma, exclusive of M)
- 60 points from M to K (inclusive of M, exclusive of K)
- 60 points from K to Gamma (inclusive of K, inclusive of Gamma)

Total: 80 + 60 + 60 = 200 q-points. At each q-point, compute all 4 eigenvalues of D(q), sort in ascending order.

Save as `dispersion_2d.npz` with keys:
- `q_points` (200, 2): q-vectors in Cartesian coordinates
- `q_distance` (200,): cumulative distance along the path (for plotting)
- `frequencies` (200, 4): omega values, sorted ascending at each q-point

For `results.json`, count **all raw eigenvalues strictly below -1e-10** on this 200-point path, before clipping or taking square roots, as `negative_eigenvalue_count`. Include both Gamma endpoints; do not count the separate DOS grid. Report `freq_range` as the smallest nonzero and largest path frequencies after roundoff cleanup, excluding the translational zeros from the minimum. Report the two acoustic frequencies at the first Gamma point in `acoustic_at_gamma`.

Self-checks:
- At both Gamma endpoints: two acoustic branches should be zero (absolute tolerance 1e-10). Two optical branches should be positive.
- The dispersion should be continuous along the path.
- No eigenvalues below the stability threshold.
- At K point: check for possible degeneracies due to symmetry.

## Tier 3: Density of States and Thermodynamics

### Phonon Density of States

Compute the phonon density of states g(omega) using the tetrahedron method (linear interpolation) on a uniform Gamma-centered q-grid of 100x100 points covering the first Brillouin zone.

The BZ is the Wigner-Seitz cell of the reciprocal lattice. For the triangular lattice, this is a regular hexagon. Sample q-points on a uniform grid in the parallelogram spanned by b1 and b2:

    q = (n1/N1)*b1 + (n2/N2)*b2,  n1 = 0,...,N1-1,  n2 = 0,...,N2-1

with N1 = N2 = 100 (10000 q-points total).

Divide each grid cell into two triangles along its diagonal from (n1, n2) to (n1+1, n2+1), with indices taken modulo N (the grid is periodic), and apply the linear tetrahedron method (in 2D, these are triangles, not tetrahedra) to compute g(omega): within each triangle, each branch's frequency is the linear interpolation of its values at the three corners, and every triangle carries an equal share of the Brillouin zone.

Output the DOS on 500 equal-width omega bins spanning omega=0 to omega_max (the maximum frequency found on the q-grid, rounded up to the next 0.1). The value for each bin is the density averaged over that bin: the exact integral of the linear-triangle density over the bin, divided by the bin width.

Normalization: the integral of g(omega) over omega must equal 4 (= number of branches = 2 atoms x 2 dimensions).

Save as `dos.npz` with keys:
- `omega_bins` (500,): bin centers
- `dos` (500,): g(omega) averaged over each bin

### Thermodynamic Properties

Using the computed DOS, calculate the following thermodynamic quantities at 20 logarithmically spaced temperatures from T = 0.01 to T = 100.0 (in units where k_B = 1):

1. **Vibrational energy** (per unit cell):

       E(T) = integral g(omega) * hbar*omega * [n_BE(omega,T) + 1/2] d(omega)

   where n_BE = 1/(exp(hbar*omega/(k_B*T)) - 1) is the Bose-Einstein distribution. Use hbar = 1.

2. **Heat capacity** (per unit cell):

       C_v(T) = dE/dT = integral g(omega) * (hbar*omega)^2/(k_B*T^2) * exp(hbar*omega/(k_B*T)) / (exp(hbar*omega/(k_B*T)) - 1)^2 * k_B * d(omega)

   With k_B = 1 and hbar = 1:

       C_v(T) = integral g(omega) * (omega/T)^2 * exp(omega/T) / (exp(omega/T) - 1)^2 d(omega)

3. **Helmholtz free energy** (per unit cell):

       F(T) = integral g(omega) * [hbar*omega/2 + k_B*T * ln(1 - exp(-hbar*omega/(k_B*T)))] d(omega)

   With k_B = 1 and hbar = 1:

       F(T) = integral g(omega) * [omega/2 + T * ln(1 - exp(-omega/T))] d(omega)

Evaluate each integral as a sum over the 500 DOS bins, integral g(omega) * f(omega) d(omega) = sum_i g_i * f(omega_i) * delta_omega, where g_i is the bin-averaged DOS, omega_i the bin centre and delta_omega the bin width; the DOS integral used for normalization is likewise sum_i g_i * delta_omega.

Note: Skip the omega=0 contribution (acoustic modes at Gamma) to avoid division by zero and log(0). In practice, g(omega) should be zero or negligible at omega=0.

Save as `thermodynamics.npz` with keys:
- `temperatures` (20,): T values
- `energy` (20,): E(T) values
- `heat_capacity` (20,): C_v(T) values
- `free_energy` (20,): F(T) values

Physical self-checks:
- At high T, C_v should approach the classical Dulong-Petit limit: C_v -> n_branches * k_B = 4.0
- At low T, C_v should vanish (quantum freeze-out of modes)
- For a 2D system at low T, C_v ~ T^2 (not T^3 as in 3D)
- Free energy F should decrease monotonically with increasing T. At sufficiently high T, F should be negative (entropy-dominated). At low T, F may be positive due to zero-point energy.
- Energy E should be monotonically increasing with T

## Required Output

Save every array as finite float64 values; each `.npz` file holds exactly the keys listed for it, and `results.json` holds exactly the keys shown below, at the top level and within each tier. Use JSON integers for counts and both grid dimensions, and finite JSON numbers for physical quantities (including list entries). Strings and booleans are not numbers.

1. `diatomic_1d.npz`: Tier 1 benchmark (1D chain dispersion)
2. `dispersion_2d.npz`: Tier 2 (2D dispersion along high-symmetry path)
3. `dos.npz`: Tier 3 (phonon density of states)
4. `thermodynamics.npz`: Tier 3 (thermodynamic properties vs temperature)
5. `results.json`:
   ```json
   {
     "tier1": {
       "optical_frequency_at_gamma": <float>,
       "max_acoustic_at_gamma": <float>,
       "num_q_points": 101
     },
     "tier2": {
       "num_q_points": 200,
       "num_branches": 4,
       "freq_range": [<min_nonzero>, <max>],
       "negative_eigenvalue_count": <int>,
       "acoustic_at_gamma": [<float>, <float>]
     },
     "tier3": {
       "omega_max": <float>,
       "dos_integral": <float>,
       "cv_high_T": <float>,
       "cv_low_T": <float>,
       "num_temperatures": 20,
       "q_grid_size": [100, 100]
     }
   }
   ```

## Constraints

- Python 3.12 with NumPy and SciPy is installed as `python`; the machine has no network
- No phonon or materials science frameworks (phonopy, ASE, DFTK, etc.)
- Wall-clock limit: 5 hours on a standard 4-core machine at ~3 GHz
