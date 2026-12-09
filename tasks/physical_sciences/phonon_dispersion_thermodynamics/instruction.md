You are working on a Linux machine.

## Your Task
Use the staged problem statement to compute the phonon dispersion relation, phonon density of states, and thermodynamic properties for the specified 2D hexagonal lattice.

## Input Files
- Problem specification: `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/input/problem_spec.md`

Python 3.12 with NumPy and SciPy is installed as `python`; the machine has no network.

## What You Must Do
1. Read `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/input/problem_spec.md` carefully and follow its lattice geometry, path discretization, density-of-states conventions, and output contract exactly.
2. Construct the dynamical matrix yourself; do not use phonon or materials-science frameworks such as phonopy or ASE.
3. Write the five required deliverables under `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output`:
   - `diatomic_1d.npz`
   - `dispersion_2d.npz`
   - `dos.npz`
   - `thermodynamics.npz`
   - `results.json`
4. Keep all final deliverables inside `/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base/output`.

Scoring: every array and value is compared with a reference computed from the specification: the grids (q-points, path distances, bin centres, temperatures) to relative 1e-10, the 1D chain's frequencies to relative 1e-8 (absolute 1e-10), the 2D frequencies to relative 1e-6 (absolute 1e-8), and the density of states and thermodynamic quantities to relative 2e-3 (absolute 1e-5), with each value in `results.json` held to the tolerance of what it summarizes (the acoustic frequencies at Gamma to absolute 1e-10, the counts exactly); the score is 1 only if all of them match.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
