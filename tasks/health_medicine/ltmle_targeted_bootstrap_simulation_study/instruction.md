You are working on a Linux R biostatistics simulation benchmark. The machine has 4 CPUs and 15 GB of memory and no network access.

Read these staged inputs first:
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/LTMLE_Targeted_Bootstrap_Task_INPUT/01_data_generation_longitudinal.R`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/LTMLE_Targeted_Bootstrap_Task_INPUT/lmtp-bootstrap`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/LTMLE_Targeted_Bootstrap_Task_INPUT/tmleVariance.pdf`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/public_benchmark/SCIENTIFIC_CONTRACT.md`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/public_benchmark/reference_summary.csv`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/public_benchmark/study_plan_public.json`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/public_benchmark/study_plan_public.csv`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/input/public_benchmark/runtime_manifest.json`

Your job is to reconstruct the missing longitudinal simulation pipeline and write the required deliverables under `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output`.

Runtime:
Use `/opt/R/4.3.2/bin/Rscript` (R 4.3.2) for every R session, including analysis; it is the only R on this machine, and `R` and `Rscript` on PATH are the same installation.
Use the installed task-controlled package closure in `input/public_benchmark/runtime_manifest.json`; do not install replacement CRAN/GitHub packages.
`parallel::detectCores()` reports the host's CPUs, not the 4 of this machine. `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` are set to 1, the contract's one BLAS/OpenMP thread, and `MC_CORES` to 4.
`pdflatex` (TeX Live from Ubuntu 22.04) and poppler's `pdftotext`, `pdfinfo` and `pdftoppm` are installed.
From `output/`, run `/opt/R/4.3.2/bin/Rscript 05_run_full_simulation_longitudinal.R`.

Required pipeline files:
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/02_variance_methods_longitudinal.R`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/03_simulation_runner_longitudinal.R`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/04_analysis_functions_longitudinal.R`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/05_run_full_simulation_longitudinal.R`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/06_analyze_part2_results_longitudinal.R`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/06b_analyze_by_sample_size.R`

Required generated outputs:
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/summary.csv`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/report.pdf`
- `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output/raw_results.csv`

Requirements:
1. Use the bundled longitudinal DGP, the local `lmtp-bootstrap` source tree, the variance paper, and the public benchmark materials under `input/public_benchmark/`.
2. Cover the two public benchmark scenarios from `study_plan_public.json` and generate your own `summary.csv` plus `report.pdf` from a working pipeline.
3. The public benchmark summary is visible for orientation, but do not treat it as a file to relocate or copy into `output/`.
4. Follow scientific contract v2 (2026-09-10). Standard uses paired EIF variance. Full-data targeting uses cumulative density ratios; its point is shared by both targeted-bootstrap methods.
5. `05` must honor a local `fixture_smoke_plan.csv` in place of the public plan. The evaluator copies only your six R scripts, stages sibling input/, then executes `05` and the two documented analysis functions in separate R sessions. Exact APIs, seed schedule, schemas, and numerical boundary rules are in `SCIENTIFIC_CONTRACT.md`.
6. Generate raw results, derive summary from them, and discuss the study and numerical diagnostics in your report. No dropped replications or bootstrap draws. Keep persistent solver-created files under `/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base/output`. Temporary scratch in the system temporary directory is fine; it is not staged for the rerun. Do not modify the inputs.

How the evaluator scores your work (1 if every check below passes, otherwise 0):
- The six scripts, `raw_results.csv`, `summary.csv` and `report.pdf` are copied out of `output/` (regular files only; symbolic links are not copied).
- Public run: `raw_results.csv` must follow the contract's schema, plan metadata, truth and interval rules, and is compared row by row, per (method, scenario, replicate_id), with the evaluator's own run of the public plan: `estimate` and `std_error` within 1e-5, `conf_low` and `conf_high` within 1e-4. `summary.csv` must be derived from it by the contract's formulas (six decimals).
- Rerun: on a fresh copy of this machine, the evaluator places your six scripts and a `fixture_smoke_plan.csv` with a different plan (two scenarios with their own sample sizes, replication and truth seeds, B and folds) in an empty `output/` next to a copy of `input/`, sets `LTMLE_HIDDEN_SMOKE_DGP_SOURCE`, and runs the contract's three commands as another unprivileged account with no network access: any `parallel::makeCluster`/`makeForkCluster` cluster (FORK clusters also use local sockets), PSOCK, or future multisession/cluster plan cannot start there; fork-and-pipe workers (`parallel::mclapply`/`mcparallel`, future's `multicore`) can. Each command must exit successfully, the three within 2400 seconds together and each within 1800. It deletes `summary.csv` after the first command, so `analyze_part2_results_longitudinal()` must write `summary.csv`, recomputed from `raw_results.csv`, into `output_dir`. The rerun's `raw_results.csv` is then checked as the public one, against the stored estimates, SEs and interval endpoints and independently computed scenario-specific truths (within 1e-6), its `summary.csv` must be derived from it, `05` or `06` must have written a readable `report.pdf` with at least one page on that plan too. Only the public report is reviewed for content.
- `analyze_results_by_sample_size()` must return actual results grouped by plan/raw sample size, not just labels: a data frame with `n` or `sample_size`, or one nonempty table per size in a list, identified by such a column, the single size in its name (e.g. `n=240`), or a scalar `n` attribute. Include all method/scenario rows at the correct sizes, or per-size method means without `scenario`, with at least one summary metric. Membership, method coverage and returned summary metrics are checked against the recomputed results. See the contract for column names.
- Public report: a reviewer model reads the text and every page image of `report.pdf` (at most 60 pages, 20 MB and 200,000 extracted characters) alongside the study design, verified public results and diagnostic reference. Each point is decided by majority over up to three reviews; two reviews agreeing on all points suffice. Style and layout are not graded.
  - Discuss bias, variance calibration, coverage, interval width, model misspecification, Monte Carlo precision and numerical diagnostics.
  - Present results for all four methods and both scenarios in a table, list or labelled figure consistent with `summary.csv` at the precision shown.
  - Discuss coverage Monte Carlo precision correctly for the coverage and scope claimed. An uncorrected contradiction, including an incorrect inference from correct standard errors, fails this point. No particular test or wording is required.
  - Scientific claims anywhere in the report, including the conclusions, must not materially contradict the results, estimand or supplied design.
  - Record actual endpoint and zero-total-weight targeting steps across both arms, full data and all bootstrap draws. Report separate counts or clearly scoped combined totals. Distinguish steps from affected draws, replications and individual zero weights. Record numerical warnings including those from nuisance fits; no fixed warning count is required. Counts, event presence and any breakdowns must agree with the run. The extracted step totals and warning presence are checked against the public-plan reference.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
