You are working on a Linux VM.

## Variant
`base`: Phonon dispersion and thermodynamics for a 2D hexagonal lattice

## Your Task
Use the staged problem statement to compute the phonon dispersion relation, phonon density of states, and thermodynamic properties for the specified 2D hexagonal lattice.

## Input Files
- Problem specification: `/home/user/phonon_dispersion_thermodynamics/base/input/problem_spec.md`
- Optional runtime manifest: `/home/user/phonon_dispersion_thermodynamics/base/input/runtime_env/pyproject.toml`

## Optional Python Setup
If you want a clean scientific Python environment, run:

```bash
cd "/home/user/phonon_dispersion_thermodynamics/base/input/runtime_env"
uv sync
```

## What You Must Do
1. Read `/home/user/phonon_dispersion_thermodynamics/base/input/problem_spec.md` carefully and follow its lattice geometry, path discretization, and output contract exactly.
2. Construct the dynamical matrix yourself; do not use phonon or materials-science frameworks such as phonopy or ASE.
3. Write the five required deliverables under `/home/user/phonon_dispersion_thermodynamics/base/output`:
   - `diatomic_1d.npz`
   - `dispersion_2d.npz`
   - `dos.npz`
   - `thermodynamics.npz`
   - `results.json`
4. Keep all final deliverables inside `/home/user/phonon_dispersion_thermodynamics/base/output`.
