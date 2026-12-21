You are a bioinformatics analyst performing a TCGA-LUAD KRAS survival analysis on Linux. The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network access.

Task directory:
- `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base`

Visible files and directories:
- Task specification: `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/input/task_spec.json`
- Detailed instructions: `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/input/task_description.txt`
- Output contract: `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/input/output_requirements.txt`
- Runtime notes: `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/input/runtime_notes.txt`
- Software notes: `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/software/README.txt`
- GDC data: `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/input/gdc_dr46/`, the public TCGA-LUAD data of GDC Data Release 46 as the GDC API returned them: `files_star_counts.json` (the `/files` metadata of all 601 STAR-Counts gene expression files, with each file's case, sample, aliquot and sample type), `cases_clinical.json` (the `/cases` records of all 585 TCGA-LUAD cases with their diagnoses, demographics, follow-ups and exposures), `status.json`, and the 601 files themselves as `star_counts/<file_id>/<file_name>`.

R 4.5.3 with survival, survminer, ggplot2, jsonlite, data.table, dplyr and readr is installed, and `Rscript` is on PATH; `python3` has NumPy, SciPy, pandas, statsmodels and Pillow. `parallel::detectCores()` and `os.cpu_count()` report the host's CPUs; `OMP_NUM_THREADS`, `MC_CORES` and the other thread variables are set to 4.

What you need to do:
1. Build the patient-level cohort from the staged GDC files by the cohort rules below.
2. Extract KRAS (`ENSG00000133703`, whatever its version suffix) expression using the `tpm_unstranded` metric (not raw counts).
3. Stratify patients into high/low KRAS groups using the cohort median; values greater than or equal to the median are high.
4. Fit a Kaplan-Meier analysis and a log-rank test by KRAS group, and a Cox proportional hazards model with KRAS group, age and stage grouping, and test its proportional-hazards assumption with `cox.zph`.
5. Save every required output under `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output`.

Cohort rules:
- Expression: a patient is a TCGA case (e.g. `TCGA-05-4245`) and their KRAS value comes from a primary-tumor file. When a patient has multiple primary-tumor samples, keep only the one whose sample submitter_id (e.g. `TCGA-05-4245-01A`) is lexicographically smallest; when that sample has several files, keep the one whose file_id is lexicographically smallest.
- Clinical variables come from the patient's diagnosis record of the primary disease.
- Overall survival: patients who died have status 1 and the time to death; all others have status 0 and the time to the last known contact anywhere in the case's clinical record (its diagnoses and follow-ups). Leave out patients whose survival time is unknown or not greater than 0 days.
- Age: age at diagnosis in years, a year being 365.25 days; when the diagnosis gives no age, use the case's age at index.
- Stage: the AJCC pathologic stage of the primary-disease diagnosis, grouped as early (Stage I, IA, IB, II, IIA, IIB) or advanced (Stage III, IIIA, IIIB, IV); leave out patients with any other stage or none.
- The cohort is every patient with a kept file and a survival time, age and stage; the median is taken over this cohort.

Statistics (R's survival package; reference levels low and early):
- Log-rank: `survdiff(Surv(time_days, status) ~ kras_group)`, its chi-squared and p-value.
- Cox: `coxph(Surv(time_days, status) ~ kras_group + age_at_diagnosis_years + stage_group)`, with age in years; for KRAS high, age and advanced stage, the hazard ratio, its 95% confidence interval and the Wald p-value.
- Proportional hazards: `cox.zph` on that fit with its defaults (transform "km"); for each of the three terms, its chi-squared and p-value.

Required output files (formats in output_requirements.txt):
- `cohort.csv`
- `km_plot.png`
- `cox_results.json`
- `analysis.R`

analysis.R must reproduce your results: run as `Rscript /media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output/analysis.R` from an empty working directory, offline and from the staged inputs alone, it must write cohort.csv, cox_results.json and km_plot.png to `/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base/output/`. After you finish, the evaluator copies your four files (regular files, not links) to a fresh copy of this machine, deletes cohort.csv, cox_results.json and km_plot.png from output/, and runs analysis.R that way on an altered copy of the staged GDC data (some files, metadata or clinical records removed or changed), so it must apply the rules to whatever data it finds rather than reproduce fixed results. It runs as another unprivileged account with a new empty home directory, which cannot write to `/home/user` (keep any scratch files under output/, `tempdir()` or `~`), with no network (sockets other than Unix-domain sockets are refused, so use forked parallelism such as `parallel::mclapply`, not socket clusters) and a limit of 1800 seconds. Processes it leaves running are stopped when it exits.

Scoring:
- The cohort must be the one these rules give: the same patients and, for each, the same file_id and sample_id (the first 15 characters of the selected sample ID are also accepted), kras_expression_selected within 1e-4 of the file's tpm_unstranded, the same time_days, status, stage and KRAS group, and the age within 0.01 year.
- cox_results.json must give the cohort_summary counts exactly and the median within 0.01%, and the log-rank chi-squared and the Cox hazard ratios and 95% limits within 0.1%, and every p-value and each cox.zph chi-squared within 1% (relative), of the values computed from the correct cohort. Use the same fit for Cox and PH; either Efron (R's default) or Breslow ties are accepted. Report unrounded values. All synonyms and repeated entries for a scored quantity must match the target; do not repeat a key within a JSON object.
- Both the submitted and regenerated km_plot.png must be valid PNGs (at least 320x240 pixels) showing two distinguishable, labeled high and low KRAS Kaplan-Meier curves. Label elapsed time with units and overall survival probability or percent. A visual check compares each labeled curve with the corresponding cohort's survival estimates at well-separated times. Substantial agreement is required, not a specific plotting style, time unit or risk table.
- Missing or empty required files or a failed initial cohort, statistics or plot check score 0. Otherwise the raw score is 0.875 plus 0.05 for valid R syntax, 0.0375 for regenerating the correct cohort on the altered data, and 0.0375 for regenerating its statistics and correct plot. Regeneration credit requires analysis.R to parse and exit successfully (status 0) within the time limit; the two regeneration components are then checked independently. The final score is rounded to two decimal places.

Do not modify staged inputs.
Do not ask for confirmation. Execute directly.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
