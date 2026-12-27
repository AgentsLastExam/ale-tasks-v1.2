You are a computational materials scientist working on a Linux machine with 4 CPUs, 15 GB of memory, 32 GB of disk and no network access. `OMP_NUM_THREADS` is 1 (one thread per MPI rank), so `nproc` reports 1; the CPU limit is a quota, and `mpirun` without `-np` starts 4 ranks.

## Your Task
Compute the GW-BSE absorption spectrum of bulk silicon from the staged structure and pseudopotential.

## Planning and accuracy
Choose settings for physical accuracy, not just internal consistency. Band quality (40%) covers the LDA and GW gaps, the location of the band edges and the GW gap opening. Optical quality (60%) covers the first bright excitation, the E1 and E2 features, the change due to electron–hole attraction and the spectral shape. Optical quality is compared at common broadenings, independently of the broadening you choose for the raw spectra.

Verification is limited to 30 minutes on 4 CPUs with 15 GiB. Keep the production settings reproducible within 6 minutes for band checks, 12 for screening/Sigma and 10 for optical checks. The verifier samples mean-field energies along the band path and on the optical grids, retaining band edges. Unused Sigma time goes to optics. The final 2 minutes cover setup and reporting. Exhausting a reproduction budget loses the dependent part. Both parts need Sigma, so exhausting its budget earns zero. Infrastructure failures are reported separately. Use the production input list below to avoid replaying trials.
- Use one-shot G0W0 on LDA with Sigma on the epsilon q-grid: no inner-wavefunction scissor (`evs`, `ecs`, `cvfit`), `eqp_corrections` in Sigma or `WFN_outer`. Supply a Γ-centered cubic coarse grid of at least 2×2×2, full or covering all symmetry-inequivalent points. The Γ exchange check uses references for 2³ through 8³; denser grids still need to agree with this range. Screening can use a separate whole- or half-step offset.
- Deliver complete **cubic** optical meshes in the fine eqp files; a common offset is allowed. Rectangular or patched meshes are not replayed. Use a diagonalization route, not Haydock, Lanczos, a stored Hamiltonian or stored eigenvalues. The verifier rebuilds wavefunctions and uses supported numerical settings, not arbitrary restart files or auxiliary programs.
- QE SCF sampling may use `automatic`, `gamma` or weighted `crystal`/`tpiba` lists. SCF replay covers 10–100 Ry; path interpolation supports up to 40 coarse conduction bands. Select convergence settings yourself.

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

Plot the mean-field and quasiparticle bands along the delivered path in `bandstructure_inteqp.png`. In `absorption.png`, compare the interacting and independent-particle imaginary dielectric responses versus photon energy. Label the axes, units and curves. An absent, unreadable or blank plot costs 5% of the points earned on its own part (at most 2 percentage points for bands and 3 for absorption). Numeric tables are required only for the parts that use them. The shared mean-field and Sigma evidence supports both parts and is required for either score. A failure specific to the path or optical replay loses that part.

With them, deliver the BerkeleyGW files these results come from, copied unchanged:
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/eqp1.dat`: Sigma's quasiparticle energies, the file your absorption and `inteqp` runs interpolated. Sigma's k-points must include Γ and form a coarse grid of at least `2x2x2` that `inteqp` interpolates from for `bandstructure.dat` (a Γ-only Sigma is not enough, even if the absorption run uses a scissor), and its bands must include 4 and 5. `eqp0.dat` is also accepted; if you ran Sigma in parts, concatenate their blocks.
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/sigma_hp.log`: the Sigma log the eqp file comes from. If you ran Sigma in parts, deliver each part's log as `sigma_hp_1.log`, `sigma_hp_2.log`, and so on.
- `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output/inputs/`: the input files of the QE, `pw2bgw.x` and BerkeleyGW runs that produced the delivered files (including `epsilon.inp`, `sigma.inp`, `kernel.inp` and `absorption.inp`; subdirectories are fine; additional test inputs are allowed).

Keep the actual SCF, wavefunction, converter and `inteqp` inputs, including any separate fine-grid interpolation inputs. The interpolation inputs must cover the bands they supplied; an absorption deck that only reads external tables does not document how they were interpolated. A deck used for multiple stages only needs one copy. QE, converter and `inteqp` decks are identified by content. For epsilon, Sigma, kernel and absorption use `.inp` filenames containing the program name (numbering is fine).

If you include trials, you can list **all** production inputs in `inputs/production.txt`, one exact path relative to `inputs/` per line (e.g. `bgw/absorption.inp`). Blank lines and lines starting with `#` are ignored. Only listed decks are considered in that case. Otherwise the verifier searches candidate decks within its time budget; one kernel/absorption pair must account for the optical results. Use the list for large or ambiguous studies.

## Verification
- Mean-field energies in `bandstructure.dat`, `eqp.dat` and, where required, `eqp_q.dat` are checked at corresponding points with the staged structure and pseudopotential and your SCF sampling and cutoff. The band path must also agree with converged LDA within 0.15 eV. Long paths and fine grids may be sampled. The path corrections, including Γ, must reproduce interpolation of your coarse eqp file with your `inteqp` settings.
- The Sigma eqp file must match the log. Bare exchange and the exchange-correlation potential at Γ are checked independently. The verifier rebuilds screening and compares the sum (SX−X) + CH and the quasiparticle corrections at corresponding points. Symmetry-equivalent points share a replay calculation. For coarse grids of 6×6×6 or larger the verifier recomputes Γ and a symmetry class near the conduction minimum. The screening replay uses q₀ = (0, 0, 0.001) in the verifier's primitive reciprocal basis.
- Absorption must use your own Sigma corrections: interpolation on the optical grids (including external `inteqp` tables read with `eqp_corrections`), or a scissor giving your own Γ gap correction within 0.05 eV. A literature scissor does not count. Optically used shifts must agree with independent replay within 0.03 eV by point and band; a band average is not sufficient.
- A scissor can be rigid or energy-dependent. Declare slopes through `cvfit` or the individual scissor keywords. If the operator was applied externally and absorption only reads the resulting tables, record its six numerical parameters in a comment in that absorption input: `# scissors2eqp: evs ev0 evdel ecs ec0 ecdel` (replace the names with values). This comment is unnecessary for rigid shifts. The delivered shifts must follow the declared operator within 0.001 eV.
- For each slope that changes a used shift by more than 0.001 eV from its Γ edge value, your Sigma mean-field energies must span more than 0.001 eV and the slope must explain their QP corrections better than a constant. The verifier compares RMS residuals after removing a constant offset, using either the corresponding band edge (4 or 5) across k-points or the available optically used bands on that side of the gap. No particular fitting procedure is required.
- Use an unscaled production kernel. The no-eh transition energies must agree with the optical QP energies. A complete Tamm–Dancoff diagonalization has one state per transition and preserves total oscillator strength. Declared partial diagonalization and full BSE are also supported. Excitation energies must be non-negative (a full-BSE mirror branch is not counted). The implicit and explicit diagonalization defaults are equivalent. On coarse grids below 6×6×6, or for partial, full-BSE or Voigt calculations, both spectra and states are checked by independent kernel/absorption replay. For larger grids with complete Tamm–Dancoff diagonalization and reproducible broadening, the verifier checks the matching production band counts, transition energies, dipole sum, electron–hole attraction and both reconstructed spectra without repeating the full kernel. Retain all columns. The two spectra are also checked against their eigenvalue files where the broadening model applies.

## Numeric Output Format
- All `.dat` files must contain nonempty UTF-8, whitespace-separated tables of finite numeric values. Blank lines and lines starting with `#` after optional whitespace are allowed. Un-commented text headers, including QE `&plot ... /` headers, are not accepted.
- `bandstructure.dat` has at least seven columns per data row: (1) spin; (2) band index; (3-5) the Cartesian kx, ky, kz in bohr⁻¹; (6) mean-field energy in eV; (7) GW quasiparticle energy in eV, as `inteqp` writes it. Bands 1–4 are the valence bands, 5 and above the conduction bands.

Keep the large working files (wavefunctions, dielectric matrices, kernels) outside `/media/user/data/agenthle/physical_sciences/silicon_bse_absorption/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
