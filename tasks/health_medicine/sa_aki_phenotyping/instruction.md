You are working on a clinical phenotyping task over staged synthetic MIMIC-IV style tables.

Use the staged data under `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/input`. Python 3 with pandas and NumPy is installed (`python3`). The machine has 4 CPUs and 15 GB of memory.

Your job is to identify patients who developed sepsis-associated acute kidney injury (SA-AKI) during an ICU stay by operationalizing:
- Sepsis-3 onset
- KDIGO AKI staging
- the requirement that AKI begins within 7 days after sepsis onset during the same ICU stay

Visible raw data locations:
- Hospital tables: `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/input/mimic_synthetic/hosp`
- ICU tables: `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/input/mimic_synthetic/icu`

Important raw files you will likely need: all tables under `hosp/` and `icu/`.

What you must do:
1. Read the staged raw CSV tables directly from `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/input/mimic_synthetic`.
2. Determine which ICU patients satisfy the SA-AKI definition from the staged cohort.
3. Write exactly one CSV file to `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/output/sa_aki_patients.csv`.

Output rules:
- The file must be named exactly `sa_aki_patients.csv`.
- The header row must be exactly `subject_id`.
- Each subsequent row must contain one integer `subject_id`.
- Do not add any other columns, commentary, or sidecar outputs.
- Do not modify the staged input files and do not write outside `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
