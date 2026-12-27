The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network. `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

## Your Task
Implement an exact diagonalization workflow for the spin-1/2 `J1-J2` Heisenberg antiferromagnet on a `4x4` periodic square lattice in the conserved `S_z = 0` sector.

## Visible Input
- Problem specification: `/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/input/problem_spec.md`

## Runtime
- `python` (Python 3.12) has NumPy 2.5.4 and SciPy 1.18.1 installed.
- Do not install extra packages or use external quantum frameworks.

## What You Must Produce
Write the required files under `/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/output`:
- `ground_state.npz`
- `correlations.npz`
- `dynamical_sf.npz`
- `results.json`

Tiers 1 and 2 must both pass, including their sections of `results.json`, to earn two thirds of the score. Tier 3 earns the remaining third only after both pass. Missing or invalid Tier 3 data do not erase lower-tier credit; `results.json` must still be a readable JSON object.

Tier 3 requires the fully reorthogonalized Lanczos basis as well as the response and coefficients. Save the basis evidence in `dynamical_sf.npz` as described in the specification. Symmetry-equivalent channels may share a basis.

## Important Constraints
- Follow the file schema and scientific checks in `/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/input/problem_spec.md`.
- Do not modify files under `/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base/input`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
