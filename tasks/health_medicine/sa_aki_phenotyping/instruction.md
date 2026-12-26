You are working on a clinical phenotyping task over staged synthetic MIMIC-IV style tables.

Use the staged data under `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/input`. Python 3 with pandas and NumPy is installed (`python3`). The machine has 4 CPUs and 15 GB of memory.

Your job is to identify patients who developed sepsis-associated acute kidney injury (SA-AKI) during an ICU stay by operationalizing:
- Sepsis-3 onset
- KDIGO AKI staging
- the requirement that AKI begins within 7 days after sepsis onset during the same ICU stay

For this cohort, date a qualifying Sepsis-3 episode to suspected infection: the earlier event in a qualifying culture–antibiotic pair. Organ dysfunction is required. Measurements shortly before ICU entry may support that determination, but do not move the onset clock to the first abnormal measurement or exclude an episode for that reason alone.

Use the first qualifying in-stay episode. Do not move an out-of-stay suspicion time to ICU entry; consider other eligible pairs in the stay. Both sepsis onset and the first AKI onset must be at or after `intime` and before `outtime` for the same `stay_id`, with 0 to 168 hours between them, inclusive. Include a patient if any one stay qualifies.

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
- Do not modify the staged input files. Keep your work under `/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base/output`. You may use temporary scripts and intermediate files there; remove them before finishing. Leave only the CSV, with no other columns, commentary, or sidecar outputs.

Only the named CSV is collected and scored. Full credit requires the exact set of patients; row order does not matter. There is no partial credit.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
