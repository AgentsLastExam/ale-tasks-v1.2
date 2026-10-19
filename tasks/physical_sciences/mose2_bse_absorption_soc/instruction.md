You are a computational materials scientist working on a Linux VM.

## Your Task
Compute the SOC-enabled GW-BSE optical response of monolayer MoSe2 from the staged structure and pseudopotentials.

## Input Files
- MoSe2 structure: `/home/user/mose2_bse_absorption_soc/base/input/MoSe2.vasp`
- Mo pseudopotential: `/home/user/mose2_bse_absorption_soc/base/input/Mo.soc.upf`
- Se pseudopotential: `/home/user/mose2_bse_absorption_soc/base/input/Se.soc.upf`

## Software
Use the task-local command-line tools staged here:
- `/home/user/mose2_bse_absorption_soc/base/software/bin/pw.x`
- `/home/user/mose2_bse_absorption_soc/base/software/bin/mpirun`
- `/home/user/mose2_bse_absorption_soc/base/software/bin/pw2bgw.x` (serial, spinor-capable; see `/home/user/mose2_bse_absorption_soc/base/software/README.md`)
- `/home/user/mose2_bse_absorption_soc/base/software/bin/epsilon.cplx.x`
- `/home/user/mose2_bse_absorption_soc/base/software/bin/sigma.cplx.x`
- `/home/user/mose2_bse_absorption_soc/base/software/bin/kernel.cplx.x`
- `/home/user/mose2_bse_absorption_soc/base/software/bin/absorption.cplx.x`

## What You Must Do
1. Create the missing Quantum ESPRESSO and BerkeleyGW input decks from scratch.
2. Run the monolayer MoSe2 QE workflow with explicit SOC / noncollinear settings.
3. Run the BerkeleyGW workflow needed for the required BSE absorption output, including the 2D truncation treatment.
4. Save the required outputs exactly under `/home/user/mose2_bse_absorption_soc/base/output`.

## Required Output Files
- `/home/user/mose2_bse_absorption_soc/base/output/MoSe2_bands.dat.gnu`
- `/home/user/mose2_bse_absorption_soc/base/output/MoSe2_bands.png`
- `/home/user/mose2_bse_absorption_soc/base/output/absorption_eh.dat`
- `/home/user/mose2_bse_absorption_soc/base/output/exciton_absorption_spectra_avg.png`

Do not write outputs outside `/home/user/mose2_bse_absorption_soc/base/output`.
