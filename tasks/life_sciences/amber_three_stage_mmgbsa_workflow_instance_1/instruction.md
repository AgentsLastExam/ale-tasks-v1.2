The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network. `OMP_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

You are preparing a Linux Amber workflow definition for a protein-only three-chain complex.

Task directory:
- `/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base`

Input directory:
- `/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base/input`

Software:
- Benchmark-owned AmberTools 23 CLI wrapper: `/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base/software/run_ambertools.sh`
- Invoke staged AmberTools commands as: `/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base/software/run_ambertools.sh <tool> ...`
- Supported tool names: `tleap, cpptraj, MMPBSA.py, ante-MMPBSA.py, antechamber, parmchk2`
- `pmemd.cuda`, CUDA, and SLURM remain reference-environment details for the authored scripts; they are not benchmark-provided on this machine.

Your task:
1. Inspect `complex_structure.pdb` and the two markdown specs under `input/`.
2. Treat chain `A` as the receptor and chains `B` plus `C` together as the ligand.
3. Create exactly these four files under `/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base/output`:
   - `submit_min.sh`
   - `submit_prod.sh`
   - `submit_mmgbsa.sh`
   - `FINAL_RESULTS_MMGBSA.dat`

Requirements:
- Use basename `GLN_phb2_parl_pgam5_model_0` consistently in the workflow.
- `submit_min.sh` should define topology/build plus minimization and short equilibration.
- `submit_prod.sh` should define one implicit-solvent production MD stage with `pmemd.cuda`.
- `submit_mmgbsa.sh` should run `MMPBSA.py` with complex / receptor-A / ligand-BC roles wired correctly.
- The graded MMGBSA result must use the provided `input/prod.mdcrd` as trajectory input.
- Fixed deterministic calculation: use ff14SB protein topologies with mbondi3 radii; in `&gb`, set `igb=8` and `saltcon=0.150` M. Retain the AmberTools 23 classical GB/LCPO defaults (`ifqnt=0`, `molsurf=0`, `surften=0.0072`, `surfoff=0`); do not substitute another GB model. Analyze all 250 provided frames (`startframe=1`, `interval=1`, `endframe` at least 250 or omitted) using the single-trajectory protocol, with `entropy=0`. Numerical equivalents and namelist keyword case variations are accepted. Parameters in MMPBSA namelists must be comma-separated; whole-line `#` comments are supported, not inline comments. Put explicit receptor/ligand masks, if used, in `&general`, not outside namelists. Decomposition is optional.
- Topology roles must be traceable from the generated `ante-MMPBSA.py` split masks or `cpptraj` parm/parmstrip/parmwrite commands, or use the canonical prebuilt topology names: `GLN_phb2_parl_pgam5_model_0.prmtop` (or `_hmr.prmtop`) for the complex, `GLN_phb2_parl_pgam5_model_0_A.prmtop` for the receptor, and `GLN_phb2_parl_pgam5_model_0_BC.prmtop` for the ligand. Receptor suffixes `_rec`, `_receptor`, `_receptor_A` and ligand suffixes `_lig`, `_ligand`, `_ligand_BC` are also accepted. For this supplied structure, chain A occupies residues 1-299; B and C together occupy 300-964. Atom selections and topology contents must preserve this split; naming alone does not make an incorrectly built topology valid.
- The report must be the standard MMPBSA GB output, including the echoed input, topology identities, receptor/ligand masks, 250-frame summary, and finite DELTA gas/solvation/TOTAL rows with uncertainty columns. Preserve the complete result; do not submit a hand-written energy row.
- The averages in the report's Differences table (VDWAALS, EEL, EGB, ESURF, DELTA G gas, DELTA G solv and DELTA TOTAL) are compared with an independent calculation of this fixed protocol and must each agree within 0.1 kcal/mol; the DELTA TOTAL standard deviation and standard error of the mean must agree within 0.05 kcal/mol.
- Do not write extra deliverable files.

Supported shell contract (these artifacts are checked statically, not executed):
- Use bash with literal command names/paths and standalone scalar assignments. Single/double quotes, $NAME, ${NAME}, ${NAME:-literal_default}, and backslash continuations are supported. Keep each quoted shell word on one physical line.
- For script-relative paths, use $0 or ${BASH_SOURCE[0]}, dirname, pwd, or $(cd <resolved-path> && pwd). These are the only supported command substitutions. Other computed paths, arithmetic/array/glob expansion, eval, sourced scripts, and nested shell execution are not supported.
- Use sequential commands, &&/||, if/then/else/fi, and groups. Conditions may use true/false, command -v, [ ... ], [[ ... ]], or test with !, -f/-s/-e/-d/-x, and literal =/==/!= comparisons. File-existence guards must build when either topology or coordinates are missing and skip when both exist.
- Simple called helper functions, positional arguments, quoted "$@", local assignments, shift, and return are supported. Do not use loops, case/elif, traps, aliases, pipelines, background jobs, or recursive helpers. Use set only for -e, -u and -o pipefail.
- Supported commands are module load/add/purge, mkdir, mv, cp, rm, cat, printf, echo, ls, pwd, nvidia-smi, and the required Amber tools. Amber tools may be invoked directly, through command/exec/env, or through the provided run_ambertools.sh <tool> wrapper. Diagnostic commands do not establish workflow steps.
- Generate control text with cat heredocs or printf '%s\n'/'%s' and > or >>. Heredocs may use quoted delimiters (literal content), or unquoted delimiters with simple $NAME/${NAME} expansion. Input redirection with < is supported. Do not redirect file descriptors, except echo/printf diagnostics to stderr with >&2, or use process substitution.
- Put #SBATCH long-option directives before all executable statements. Preserve filename and variable-name case. Keep any required MMGBSA control text inside the submitted script; do not rely on undeclared external control files.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
