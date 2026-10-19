You are a computational materials scientist working on a Linux VM.

## Your Task
Compute the GW-BSE absorption spectrum of bulk silicon from the staged structure and pseudopotential.

## Input Files
- Silicon structure: `/home/user/silicon_bse_absorption/base/input/silicon.vasp`
- Silicon pseudopotential: `/home/user/silicon_bse_absorption/base/input/Si.UPF`

## Software
Use the task-local command-line tools staged here:
- `/home/user/silicon_bse_absorption/base/software/bin/pw.x`
- `/home/user/silicon_bse_absorption/base/software/bin/mpirun`
- `/home/user/silicon_bse_absorption/base/software/bin/epsilon.cplx.x`
- `/home/user/silicon_bse_absorption/base/software/bin/sigma.cplx.x`
- `/home/user/silicon_bse_absorption/base/software/bin/kernel.cplx.x`
- `/home/user/silicon_bse_absorption/base/software/bin/absorption.cplx.x`
- `/home/user/silicon_bse_absorption/base/software/bin/inteqp.cplx.x`

## What You Must Do
1. Create the missing Quantum ESPRESSO and BerkeleyGW input decks from scratch.
2. Run the silicon QE mean-field workflow.
3. Run the BerkeleyGW GW+BSE workflow needed for both quasiparticle and absorption outputs.
4. Save the required outputs exactly under `/home/user/silicon_bse_absorption/base/output`.

## Required Output Files
- `/home/user/silicon_bse_absorption/base/output/bandstructure.dat`
- `/home/user/silicon_bse_absorption/base/output/eqp.dat`
- `/home/user/silicon_bse_absorption/base/output/eqp_q.dat`
- `/home/user/silicon_bse_absorption/base/output/absorption_eh.dat`
- `/home/user/silicon_bse_absorption/base/output/absorption_noeh.dat`
- `/home/user/silicon_bse_absorption/base/output/eigenvalues.dat`
- `/home/user/silicon_bse_absorption/base/output/eigenvalues_noeh.dat`
- `/home/user/silicon_bse_absorption/base/output/bandstructure_inteqp.png`
- `/home/user/silicon_bse_absorption/base/output/absorption.png`

## Numeric Output Format
- All seven `.dat` files must contain nonempty UTF-8, whitespace-separated tables of finite numeric values. Blank lines and lines starting with `#` after optional whitespace are allowed. Un-commented text headers, including QE `&plot ... /` headers, are not accepted.
- `bandstructure.dat` must have at least seven columns per data row: (1) numeric field, conventionally spin, ignored by the scorer; (2) band index; (3-5) Cartesian kx, ky, kz; (6) mean-field energy in eV; (7) GW quasiparticle energy in eV. Additional numeric columns are allowed.
- Include both valence and conduction bands: use band indices <= 4 as valence and >= 5 as conduction. Native BerkeleyGW `inteqp` band tables follow this layout; a QE `bands.x` header and wrapped energy list do not.

Do not write outputs outside `/home/user/silicon_bse_absorption/base/output`.
