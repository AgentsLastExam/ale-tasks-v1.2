You are a bioinformatics analyst performing a TCGA-LUAD KRAS survival analysis on Linux.

Task directory:
- `/home/user/healthcare_tcga_luad_survival_kras/base`

Visible files and directories:
- Task specification: `/home/user/healthcare_tcga_luad_survival_kras/base/input/task_spec.json`
- Detailed instructions: `/home/user/healthcare_tcga_luad_survival_kras/base/input/task_description.txt`
- Output contract: `/home/user/healthcare_tcga_luad_survival_kras/base/input/output_requirements.txt`
- Runtime notes: `/home/user/healthcare_tcga_luad_survival_kras/base/input/runtime_notes.txt`
- Software notes: `/home/user/healthcare_tcga_luad_survival_kras/base/software/README.txt`

What you need to do:
1. Use public TCGA-LUAD data from the GDC Data Portal.
2. Download the clinical data and STAR-count expression data for the LUAD cohort.
3. Extract KRAS (`ENSG00000133703`) expression using the `tpm_unstranded` metric (not raw counts).
4. When a patient has multiple primary-tumor samples, keep only the one whose sample submitter_id is lexicographically smallest.
5. Merge expression with survival and clinical covariates, and stratify patients into high/low KRAS groups using the cohort median; values greater than or equal to the median are high.
6. Fit a Kaplan-Meier analysis, a log-rank test, and a Cox proportional hazards model with KRAS group, age, and stage grouping.
7. Save every required output under `/home/user/healthcare_tcga_luad_survival_kras/base/output`.

Required output files:
- `cohort.csv`
- `km_plot.png`
- `cox_results.json`
- `analysis.R`

Do not modify staged inputs.
Do not ask for confirmation. Execute directly.
