You are a computational materials scientist working on a Linux machine with 8 CPUs, 30 GB of memory, 32 GB of disk and no network access. `OMP_NUM_THREADS` is 1 (one thread per MPI rank), so `nproc` reports 1; the CPU limit is a quota, and `mpirun` without `-np` starts 8 ranks.

## Your Task
Compute the indirect GW quasiparticle band gap of bulk silicon from the staged structure and pseudopotential.

## Input Files
- Silicon structure: `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/input/silicon/silicon.vasp`
- Silicon pseudopotential: `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/input/silicon/Si.UPF`

## Software
Use the task-local launcher shortcut staged here:
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/software/launch_qe_bgw.sh`

Run Quantum ESPRESSO and BerkeleyGW commands through the launcher, for example:
- `bash /media/user/data/agenthle/physical_sciences/computational_materials_science/base/software/launch_qe_bgw.sh pw.x ...`
- `bash /media/user/data/agenthle/physical_sciences/computational_materials_science/base/software/launch_qe_bgw.sh epsilon.cplx.x ...`
- `bash /media/user/data/agenthle/physical_sciences/computational_materials_science/base/software/launch_qe_bgw.sh bash` to open a shell with the QE/BerkeleyGW PATH set

The launcher's PATH also holds BerkeleyGW's `kgrid.x` and its other helper programs and scripts (such as `degeneracy_check.x` and `eqp.py`); BerkeleyGW's documentation, including every input keyword, is in `/opt/qe-bgw-6.7.0-4.0/src/BerkeleyGW-4.0/documentation`. You may also use Python, shell utilities, and editors available on the machine.

## Benchmark Workflow Settings
- Run QE SCF and NSCF/bands calculations, then `pw2bgw`, BerkeleyGW `epsilon`, `sigma`, and `inteqp`.
- Use approximately `5x5x5` (from `4x4x4` to `6x6x6`) wavefunction k-point sampling, a `10 Ry` dielectric cutoff, and about `39` GW summation bands.
- Set `OMP_NUM_THREADS=1` and use no more than four MPI ranks, for example `mpirun -np 4`.
- Report the converged DFT and GW indirect gaps, identify the VBM and CBM locations, and demonstrate the quasiparticle gap opening.

## What You Must Do
1. Create the missing Quantum ESPRESSO and BerkeleyGW input decks from scratch.
2. Run the complete silicon GW workflow using the staged structure and pseudopotential.
3. Save the required outputs exactly under `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon`.

## Required Output Files
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon/bandstructure.dat`: the `bandstructure.dat` that `inteqp` writes for a high-symmetry path through Γ and X with at least 10 k-points on Γ–X, copied unchanged. Its columns are spin, band, the Cartesian k-point kx ky kz in bohr⁻¹, E(MF), E(QP) and their difference in eV; bands 1–4 are the valence bands.
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon/eqp.dat`: the `eqp.dat` that the same `inteqp` run writes, copied unchanged.
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon/bandstructure_inteqp.png`

With them, deliver the BerkeleyGW files these results come from, copied unchanged:
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon/eqp1.dat`: Sigma's quasiparticle energies, the file `inteqp` interpolated. Sigma's k-points must include Γ and form a coarse grid of at least `2x2x2` that `inteqp` interpolates from (a Γ-only Sigma is not enough), and its bands must include 4 and 5. `eqp0.dat` is also accepted; if you ran Sigma in parts, concatenate their blocks.
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon/sigma_hp.log`: the Sigma log the eqp file comes from. If you ran Sigma in parts, deliver each part's log as `sigma_hp_1.log`, `sigma_hp_2.log`, and so on.
- `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output/silicon/inputs/`: the input files of the QE, `pw2bgw.x` and BerkeleyGW runs that produced the delivered files (including `epsilon.inp` and `sigma.inp`; subdirectories are fine; additional test inputs are allowed).

The gaps must come from your own Sigma calculation. These files are checked against each other and against independent calculations: the mean-field energies in `bandstructure.dat` against an LDA calculation for the staged structure and pseudopotential at the same k-points with your cutoff and SCF k-point grid, and against a converged LDA calculation within 0.15 eV; the eqp file against `sigma_hp.log`; the bare exchange and exchange-correlation potential at Γ in `sigma_hp.log` against an independent calculation on a coarse grid from `4x4x4` to `6x6x6`; the screened-exchange and Coulomb-hole terms and the quasiparticle corrections in `sigma_hp.log`, at every k-point of the eqp file, against an independent epsilon and Sigma calculation with the settings of your delivered `epsilon.inp` and `sigma.inp`, a one-shot G0W0 on the LDA mean field with Sigma at points of the epsilon q-grid (no inner-wavefunction scissor such as `evs`/`ecs`/`cvfit`, no `eqp_corrections` in Sigma and no `WFN_outer`); the quasiparticle corrections at Γ in `bandstructure.dat` and `eqp.dat` against the eqp file; and the quasiparticle corrections at every k-point of `bandstructure.dat` against an interpolation of the eqp file onto those k-points. The verifier recomputes your epsilon and Sigma runs at your delivered settings on 4 CPUs; settings whose runs cannot all finish within 150 minutes there are not checked and count as failed.

Keep the large working files (wavefunctions, dielectric matrices) outside `/media/user/data/agenthle/physical_sciences/computational_materials_science/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
