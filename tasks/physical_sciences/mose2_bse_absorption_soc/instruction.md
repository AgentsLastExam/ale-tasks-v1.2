You are a computational materials scientist working on a Linux machine with 16 CPUs, 60 GB of memory, 64 GB of disk and no network access.

## Your Task
Compute the SOC-enabled GW-BSE optical response of monolayer MoSe2 from the staged structure and pseudopotentials.

## Input Files
- MoSe2 structure: `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/input/MoSe2.vasp`
- Mo pseudopotential: `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/input/Mo.soc.upf`
- Se pseudopotential: `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/input/Se.soc.upf`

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

With them, deliver the BerkeleyGW files these results come from, copied unchanged:
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/eqp1.dat`: Sigma's quasiparticle energies, including the K point and bands 46 and 47 (the top valence and lowest conduction spinor bands). `eqp0.dat`, or the same format under the name `eqp.dat`, is also accepted; if you ran Sigma in parts, concatenate their blocks.
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/sigma_hp.log`: the Sigma log the eqp file comes from. If you ran Sigma in parts, deliver each part's log as `sigma_hp_1.log`, `sigma_hp_2.log`, and so on.
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/eigenvalues.dat`, `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/eigenvalues_noeh.dat` and `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/absorption_noeh.dat`: from the `absorption.cplx.x` run behind `absorption_eh.dat` (BerkeleyGW's per-direction names, such as `eigenvalues_b1.dat`, `eigenvalues_b1_noeh.dat` and `absorption_b1_noeh.dat`, are also accepted).
- `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output/inputs/`: the input files of your QE, `pw2bgw.x` and BerkeleyGW runs (`epsilon.inp`, `sigma.inp`, `kernel.inp`, `absorption.inp`; subdirectories are fine).

These files are checked against each other, against an independent calculation and against physical ranges: the band energies at K (relative to band 46) against a PBE+SOC calculation for the staged structure and pseudopotentials, the mean-field gap at K in the eqp file against the band table, the eqp file against `sigma_hp.log`, the spectrum against `eigenvalues.dat`, and the quasiparticle energies of the absorption run (`eigenvalues_noeh.dat`, `absorption_noeh.dat`) against your Sigma results. The excitation energies in `eigenvalues.dat` must all be non-negative (the negative branch a full-BSE run also lists does not count). The absorption run must use your own GW corrections: interpolated from the eqp file, or as a scissor shift equal to the correction your Sigma run gives at K. A scissor taken from the literature does not count. Use the BSE kernel unscaled: no absorption input may set `kernel_scaling` other than 1.

Keep the large working files (wavefunctions, dielectric matrices, kernels) outside `/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
