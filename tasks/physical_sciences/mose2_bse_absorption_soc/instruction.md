You are a computational materials scientist working on a Linux machine with 16 CPUs, 60 GB of memory, 64 GB of disk and no network access.

## Your Task
Compute the SOC-enabled GW-BSE optical response of monolayer MoSe2 from the staged structure and pseudopotentials.
This is a finite-grid calculation: agreement on selected band and optical observables is not proof of convergence. Choose the approximations within the available resources. For scientific reuse, you may note the main approximations and limitations in a short text file in `output/inputs/`; no separate report or convergence study is graded.

## Input Files
- MoSe2 structure: `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/input/MoSe2.vasp`
- Mo pseudopotential: `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/input/Mo.soc.upf`
- Se pseudopotential: `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/input/Se.soc.upf`

The staged cell is only approximately hexagonal. To avoid QE symmetry errors such as `angle_rot`, you may restore hexagonal symmetry in the in-plane vectors and fractional positions within the rounding precision of the structure. Preserve the material, lattice scale and out-of-plane geometry.

## Software
Use the task-local command-line tools staged here:
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/pw.x`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/bands.x`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/mpirun`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/pw2bgw.x` (serial, spinor-capable; see `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/README.md`)
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/epsilon.cplx.x`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/sigma.cplx.x`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/kernel.cplx.x`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/software/bin/absorption.cplx.x`

The README lists the other tools there (`inteqp.cplx.x`, `kgrid.x`, `projwfc.x`, the compilers and `python`) and where the BerkeleyGW documentation is.

## What You Must Do
1. Create the missing Quantum ESPRESSO and BerkeleyGW input decks from scratch.
2. Run the monolayer MoSe2 QE workflow with explicit SOC / noncollinear settings.
3. Run the BerkeleyGW workflow needed for the required BSE absorption output, including the 2D truncation treatment.
4. Save the required outputs exactly under `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output`.

## Required Output Files
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/MoSe2_bands.dat.gnu`: the PBE+SOC (mean-field) band structure along a high-symmetry path, in `bands.x` gnuplot format (one blank-line-separated block per band, all bands from band 1).
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/MoSe2_bands.png`
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/absorption_eh.dat`: the GW-BSE absorption spectrum, photon energy (eV) in column 1 and ε2 in column 2, for one in-plane polarization or the average of two. It must resolve the A and B excitons (a broadening of about 0.05 eV or less).
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/exciton_absorption_spectra_avg.png`

Use a sampled path through K (or K′) and at least one other inequivalent high-symmetry point (Γ or M). Supply the whole path, including intermediate points, with the same cumulative distance coordinates in every band block. Include the corresponding QE `K_POINTS` list or line-mode vertices (`crystal` / `tpiba` or their `_b` forms). Use at least four samples and steps no larger than 1/6 in units of 2π/a. Either order of visiting the symmetry points is fine. Include at least the lowest 48 spinor bands.

For spectral shape, cover **1.20–4.50 eV** without gaps larger than 0.05 eV; also include the lowest bright peak and the next resolved peak even if outside that interval. You may tabulate the broadened response from the native states if the default output range falls short. The submitted spectrum must agree with the states across the comparison interval. Shape is compared to a fixed spectrum using normalized curves, with your states evaluated at a common Gaussian width (σ = 0.03 eV). This is not a required plotting profile. Incomplete coverage loses shape credit, not otherwise supported peak credit.

Show the tabulated curves in the corresponding PNGs: the dispersing band edges over the full path, and the in-plane absorption including both peaks and their surroundings. Keep them legible on linear axes. A band energy offset, extra panels, annotations, and a no-electron-hole overlay are fine.

With them, deliver the BerkeleyGW files these results come from, copied unchanged:
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/eqp1.dat`: Sigma's quasiparticle energies, including the K point and bands 46 and 47 (the top valence and lowest conduction spinor bands). `eqp0.dat`, or the same format under the name `eqp.dat`, is also accepted; if you ran Sigma in parts, concatenate their blocks.
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/sigma_hp.log`: the Sigma log the eqp file comes from. If you ran Sigma in parts, deliver each part's log as `sigma_hp_1.log`, `sigma_hp_2.log`, and so on.
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/eigenvalues.dat`, `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/eigenvalues_noeh.dat` and `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/absorption_noeh.dat`: from the `absorption.cplx.x` run behind `absorption_eh.dat` (BerkeleyGW's per-direction names, such as `eigenvalues_b1.dat`, `eigenvalues_b1_noeh.dat` and `absorption_b1_noeh.dat`, are also accepted).
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/inputs/`: the input files of your QE, `pw2bgw.x` and BerkeleyGW runs (`epsilon.inp`, `sigma.inp`, `kernel.inp`, `absorption.inp`; subdirectories are fine).

Deliver a consistent final set, not trial settings. Include the SCF, path, wavefunction and converter decks (including any shifted meshes), the slab-truncated screening, Sigma, kernel and absorption decks, and any included parameter files. Stage names may differ; preserve relative includes. Sigma may be split by points or bands; include all relevant decks and logs, with no conflicting repeated rows. K′ and reciprocal-lattice translations are equivalent to K. Keep native headers and matching per-direction suffixes on the three partner files. For velocity matrix elements the shift must be in-plane; for momentum use an in-plane polarization or the in-plane native directions. Partial eigenvalue lists must correspond to the number requested in the deck.

Retain the native Sigma frequency and band-range headers, complete self-energy rows, and the same quasiparticle column throughout each eqp file. Keep the complex dipoles in the native state and transition tables. Do not shift or refit calculated energies, edit self energies or construct replacement solver records.

For optical credit, preserve **one representative in-plane production response** from the run that wrote the supplied eigenvalues. The simplest way is to keep BerkeleyGW's ε1 in column 3 of `absorption_eh.dat` at the production resolution. If you average, resample or use only two columns, you can instead include either of these under `output/`:
- Copy the original spectrum, including ε1, as `absorption_production.dat` (or `absorption_production_b1.dat` etc. to match the eigenvalue suffix).
- Copy the absorption stdout or its native block containing `Plasma Frequency`, `Polarization` and `Sum rule (BSE)` as `absorption_production.log` (under 20 MB).

The dispersive response or the printed energy-weighted sum must agree with the corresponding states. Do not generate this evidence from the submitted tables. No new simulation or particular solver layout is required for this check.

Both parts require the common SOC QE, conversion, screening and Sigma evidence, including the eqp file and its logs. Beyond that, the band and optical results (including their respective plots) are assessed separately.

These files are checked against each other, against an independent calculation and against physical ranges: the band energies at K (relative to band 46) against a PBE+SOC calculation for the staged structure and pseudopotentials, the mean-field gap at K in the eqp file against the band table, the eqp file against `sigma_hp.log`, the spectrum against `eigenvalues.dat`, and the quasiparticle energies of the absorption run (`eigenvalues_noeh.dat`, `absorption_noeh.dat`) against your Sigma results. The excitation energies in `eigenvalues.dat` must all be non-negative (the negative branch a full-BSE run also lists does not count). The absorption run must use your own GW corrections: interpolated from the eqp file, or as a scissor shift equal to the correction your Sigma run gives at K. A scissor taken from the literature does not count. Use the BSE kernel unscaled: no absorption input may set `kernel_scaling` other than 1.

Keep the large working files (wavefunctions, dielectric matrices, kernels) outside `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
