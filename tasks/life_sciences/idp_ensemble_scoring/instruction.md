The machine has 16 CPUs, 60 GB of memory and 40 GB of free disk, and no network access. `OMP_NUM_THREADS`, `MKL_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are 16; Python's `os.cpu_count()` reports the host's CPUs, not these 16. You are a computational structural biologist. Your task is to rank 5 IDP (intrinsically disordered protein) ensemble generation models by how well their ensembles match experimental NMR data.

## Your Task

Back-calculate the observables, score each ensemble against the experimental data, then normalize and rank the models. Steps 2–4 define the quantities to report: preserve the specified inputs, model and atom settings, conformer weights, uncertainties, likelihoods and aggregation rules. The named APIs describe the reference computation, not a required sequence of calls. Equivalent local implementations, including different batching or arithmetic optimizations, receive the same credit. The resource limits still apply.

### Step 1: Set up your environment
Use the isolated Python 3.7.12 environment at `/opt/idp-py37` (interpreter `/opt/idp-py37/bin/python`) for the supplied legacy models; numpy==1.19.0, pandas==1.1.0, biopython==1.74, scikit-learn==0.22, joblib==0.17.0, scipy==1.5.4, matplotlib==3.3.0, and tqdm==4.66.1 are installed in it. The package pins are also in `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/runtime-requirements.txt`. Do not load these pickles under a modern incompatible sklearn/Python runtime.
Copy the supplied `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/CSpred/bins/mkdssp` into a private executable directory, make that copy executable, provide a `dssp` alias, and prepend it to PATH. Keep task-local environments and scratch under output/.

### Step 2: Back-calculate observables
For each (model, protein, conformer):
- Chemical Shifts (CS): use UCBShift-X only, `CSpred.py -x --pH 5`, equivalently `calc_sing_pdb(pH=5, TP=False, ML=True)`. Use the supplied R0/R1 models and stock feature defaults; do not use UCBShift-Y or combined mode. Select the `atomname + '_X'` prediction for each experimental `resnum`, in experimental row order. Do not discard requested measurements.
- For practical runtime, `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/cached_cspred.py` supplies `CachedUCBShiftX.predict_features(frames)` and `experimental_shifts`. One option is to build frames with `CSpred.build_input(pdb, pH=5)`, cache models once and batch independent feature rows. The helper does not contain results or perform ensemble scoring. A new CLI/model reload per conformer is unnecessarily expensive. Bound feature workers to 12, RF prediction workers to 4, and BLAS/OMP threads to 1 on the 16-core machine.
Give each feature worker its own scratch working directory. Keep models in one prediction process instead of copying them into feature workers.
- J-couplings (JC), NOE, PRE: match the supplied `xeisd.calculator.BACK_Calculators` on chain A, with `heavy_atom_substitute=False` for NOE and PRE. Preserve the supplied JC cosine/Karplus convention; NOE expands ambiguous hydrogen assignments with inverse-sixth-power distance averaging; PRE uses the supplied first hydrogen fallback. Do not substitute heavy atoms or different atom options.

### Step 3: Score ensembles
Use exactly conformers 1_validated.pdb through 200_validated.pdb for every declared model/protein, each with weight 1/200. Preserve all 19 proteins and all five models. No subsampling, reweighting, ensemble optimization, or silent omissions.
The reference computation uses `xeisd.parser.read_bc_data(array, observable)` with its supplied uncertainty defaults, then `XEISD(..., nres=chain_A_residue_count, pool_size=200).calc_scores([observable], list(range(200)))`. The raw log-likelihood score is element 1 of the returned observable entry, not MAE. Keep both the back-calculation and experimental uncertainties and the likelihood definition unchanged. Required back-calculations and scores must be finite; diagnose failures rather than filling them with zeros or excluding them.

### Step 4: Normalize and rank
- Use the exact observable protein sets in `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/info.py`: 19 CS, 5 JC, 3 NOE, 3 PRE, and the 5-protein NOE/PRE union.
- For CS and JC separately, build a method x protein raw-score matrix on that observable's protein set. Min-max normalize each protein column across the five methods: (X - Xmin) / (Xmax - Xmin). Row-mean gives CS or JC.
- For NOE/PRE, first sum available raw NOE and PRE scores per method/protein, then normalize across methods per protein on the union of the NOE and PRE sets, then row-mean over those five proteins. A protein with both modalities appears once. Do not average separately normalized NOE/PRE results.
- For each (method, protein), sum the available per-observable raw scores into raw_total[method, protein]. Min-max normalize each protein column of raw_total across methods. Row-mean gives the Total score. Rank by Total descending (higher = better experimental agreement, on [0, 1]). Total uses all 19 proteins and counts each available CS, JC, NOE, PRE raw score once. It is not the sum or mean of the normalized display columns.
- If a protein column has exactly zero span across the five models, assign 0.5 to every method for that column and retain it in the row-mean. Missing required scores are errors, not degenerate columns. Keep full precision until serialization. Break exact Total ties by Method ascending.

### Step 5: Save output
Save the final results as a CSV file to:
`/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output/Final_Output.csv`

The CSV must have these exact columns: Method, Total, CS, JC, NOE/PRE
Each row is one model (Model1 through Model5).
Submit a regular UTF-8 file of at most 1,000,000 bytes. Include each column and each model exactly once, with no extra columns or rows. All 20 numeric fields must be finite and in [0, 1]. Row and column order do not matter. A UTF-8 BOM, standard CSV quoting and equivalent numeric representations are accepted.

A missing, malformed or incomplete table earns zero for the whole submission. In a valid table, each of the 20 numeric cells earns 1/20 of the score if its absolute difference from the independent reference is at most 0.001. The ranking follows from Total; it earns no separate points. Only the CSV is graded; no code or execution log is required. This comparison measures numerical agreement, not how the table was produced. Do not impute missing raw scores.

## Input Data
- `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/Ensembles/` -- 5 models (Model1-5), each with protein subdirectories containing 200 conformer PDB files
- `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/Experimental_Data/` -- experimental NMR data per protein. The optional `xeisd.parser.EXP_DATA_LIB` lookup misreads underscores in the parent path. You can pass the file paths explicitly; relative to this directory they are `<protein>/<protein>_<observable>_exp.txt` with the observable in lowercase.
- `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/CSpred/` -- UCBShift tool with models and binaries
- `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/xeisd/` -- X-EISD scoring module
- `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/input/info.py` -- defines test protein sets per observable

## Output
Save your final CSV to: `/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output/Final_Output.csv`

## Constraints
- Do NOT use web search. Use only the tools provided locally.
- Use only CS, JC, and NOE/PRE observables. Do NOT use Rg, FRET, SAXS, or any other observable type.
- Creating subprocesses and helper scripts is permitted.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
