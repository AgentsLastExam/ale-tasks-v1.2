You are a computational materials scientist working on a Linux machine with 4 CPUs, 15 GB of memory, 32 GB of disk and no network access. `OMP_NUM_THREADS` is 1 (one thread per MPI rank), so `nproc` reports 1; the CPU limit is a quota, and `mpirun` without `-np` starts 4 ranks.

## Your Task
Compute the GW-BSE absorption spectrum of bulk silicon from the staged structure and pseudopotential.

## Input Files
- Silicon structure: `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/input/silicon.vasp`
- Silicon pseudopotential: `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/input/Si.UPF`

## Software
Use the task-local command-line tools staged here:
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/pw.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/pw2bgw.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/bands.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/kgrid.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/mpirun`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/epsilon.cplx.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/sigma.cplx.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/kernel.cplx.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/absorption.cplx.x`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/software/bin/inteqp.cplx.x`

The same directory holds BerkeleyGW's `degeneracy_check.x` and `wfn_rho_vxc_info.x`, and `python`; BerkeleyGW's other helper programs (such as `scissors2eqp.x`) and scripts are in `/opt/qe-bgw-6.7.0-4.0/src/BerkeleyGW-4.0/bin` (run them with `LD_LIBRARY_PATH=/opt/qe-bgw-6.7.0-4.0/envs/qe-bgw/lib`, as the wrappers do), and its documentation, including every input keyword, in `/opt/qe-bgw-6.7.0-4.0/src/BerkeleyGW-4.0/documentation`.

## What You Must Do
1. Create the missing Quantum ESPRESSO and BerkeleyGW input decks from scratch.
2. Run the silicon QE mean-field workflow.
3. Run the BerkeleyGW GW+BSE workflow needed for both quasiparticle and absorption outputs.
4. Save the required outputs exactly under `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output`.

## Required Output Files
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/bandstructure.dat`: the `bandstructure.dat` that `inteqp` writes for a high-symmetry path through Γ and X with at least 10 k-points on Γ–X, copied unchanged.
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/eqp.dat` and `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/eqp_q.dat`: the quasiparticle energies your absorption run used on its fine grid and on its shifted fine grid: the `eqp.dat` and `eqp_q.dat` that `absorption.cplx.x` writes when it interpolates your Sigma corrections, or the ones it read with `eqp_corrections`. If the absorption run applied a scissor shift instead, deliver the fine-grid mean-field energies with that scissor applied, in the same format (for example `scissors2eqp.x` on `WFN_fi` and `WFNq_fi`). A run with the momentum operator (`use_momentum`) has no shifted fine grid and needs no `eqp_q.dat`; deliver its per-direction files (such as `eigenvalues_b1.dat`) under the names below.
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/absorption_eh.dat`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/absorption_noeh.dat`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/eigenvalues.dat`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/eigenvalues_noeh.dat`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/bandstructure_inteqp.png`
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/absorption.png`

The four absorption and eigenvalue tables are the files `absorption.cplx.x` writes, copied unchanged from the same run.

With them, deliver the BerkeleyGW files these results come from, copied unchanged:
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/eqp1.dat`: Sigma's quasiparticle energies, the file your absorption and `inteqp` runs interpolated. Sigma's k-points must include Γ and form a coarse grid of at least `2x2x2` that `inteqp` interpolates from for `bandstructure.dat` (a Γ-only Sigma is not enough, even if the absorption run uses a scissor), and its bands must include 4 and 5. `eqp0.dat` is also accepted; if you ran Sigma in parts, concatenate their blocks.
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/sigma_hp.log`: the Sigma log the eqp file comes from. If you ran Sigma in parts, deliver each part's log as `sigma_hp_1.log`, `sigma_hp_2.log`, and so on.
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/inputs/`: the input files of the QE, `pw2bgw.x` and BerkeleyGW runs that produced the delivered files (including `epsilon.inp`, `sigma.inp`, `kernel.inp` and `absorption.inp`; subdirectories are fine; additional test inputs are allowed).

These files are checked against each other, against independent calculations and against physical ranges: the mean-field energies in `bandstructure.dat`, `eqp.dat` and `eqp_q.dat` against an LDA calculation for the staged structure and pseudopotential at the same k-points with your cutoff and SCF k-point grid, and those in `bandstructure.dat` against a converged LDA calculation within 0.15 eV; the eqp file against `sigma_hp.log`; the bare exchange and exchange-correlation potential at Γ in `sigma_hp.log` against an independent calculation; the screened-exchange and Coulomb-hole terms and the quasiparticle corrections in `sigma_hp.log`, at every k-point of the eqp file, against an independent epsilon and Sigma calculation with the settings of your delivered `epsilon.inp` and `sigma.inp`, a one-shot G0W0 on the LDA mean field with Sigma at points of the epsilon q-grid (no inner-wavefunction scissor such as `evs`/`ecs`/`cvfit`, no `eqp_corrections` in Sigma and no `WFN_outer`); the quasiparticle corrections in `bandstructure.dat` against an interpolation of the eqp file onto its k-points, Γ included; the quasiparticle energies in `eqp.dat` and `eqp_q.dat` against your Sigma results; `eigenvalues_noeh.dat` against `eqp.dat` and `eqp_q.dat`; `eigenvalues.dat` against `eigenvalues_noeh.dat` (after a full Tamm-Dancoff diagonalization, one state per transition and the same total oscillator strength) and against an independent kernel and absorption calculation with the settings of your delivered `kernel.inp` and `absorption.inp` and your quasiparticle corrections; and each spectrum against its eigenvalue file. The verifier recomputes your epsilon, Sigma, kernel and absorption runs at your delivered settings on 4 CPUs; settings whose runs cannot all finish within 150 minutes there are not checked and count as failed. The absorption run must use your own GW corrections: interpolated from your Sigma results, or as a scissor shift equal to the correction your Sigma run gives at Γ. A scissor taken from the literature does not count. The excitation energies in `eigenvalues.dat` must all be non-negative (the negative branch a full-BSE run also lists does not count).

## Numeric Output Format
- All `.dat` files must contain nonempty UTF-8, whitespace-separated tables of finite numeric values. Blank lines and lines starting with `#` after optional whitespace are allowed. Un-commented text headers, including QE `&plot ... /` headers, are not accepted.
- `bandstructure.dat` has at least seven columns per data row: (1) spin; (2) band index; (3-5) the Cartesian kx, ky, kz in bohr⁻¹; (6) mean-field energy in eV; (7) GW quasiparticle energy in eV, as `inteqp` writes it. Bands 1–4 are the valence bands, 5 and above the conduction bands.

Keep the large working files (wavefunctions, dielectric matrices, kernels) outside `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
