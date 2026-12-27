You are working on a Linux machine.

## Your Task
Use the staged problem statement to compute the phonon dispersion relation, phonon density of states, and thermodynamic properties for the specified 2D hexagonal lattice.

## Input Files
- Problem specification: `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/input/problem_spec.md`

Python 3.12 with NumPy and SciPy is installed as `python`; the machine has no network.

## What You Must Do
1. Read `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/input/problem_spec.md` carefully and follow its lattice geometry, path discretization, density-of-states conventions, and output contract exactly.
2. Construct the **2D** dynamical matrix yourself; do not use phonon or materials-science frameworks such as phonopy or ASE. For the **1D** chain, the analytic dispersion and an equivalent matrix calculation earn the same credit. A separate comparison of the two is optional.
3. Write the five required deliverables under `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output`:
   - `diatomic_1d.npz`
   - `dispersion_2d.npz`
   - `dos.npz`
   - `thermodynamics.npz`
   - `results.json`
4. Keep all final deliverables inside `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output`.

Scoring checks the five numerical products. The score is 1 only if all five files meet the specified keys, shapes and types and every value matches; otherwise it is 0. Use float64 arrays and finite JSON numbers, with integers for counts and grid dimensions.

Array tolerances (relative, absolute): grids (q-points, path distances, bin centers, temperatures) (1e-10, 1e-12); 1D frequencies (1e-8, 1e-10); 2D frequencies (1e-6, 1e-8); DOS and thermodynamic quantities (2e-3, 1e-5). Acoustic frequencies at Gamma, including both ends of the 2D path, have absolute tolerance 1e-10. Summary quantities have the tolerances of what they summarize (`omega_max` uses the 2D frequency tolerances). Counts and grid dimensions must match exactly. Count path eigenvalues strictly below -1e-10 before clipping, as specified in Tier 2.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
