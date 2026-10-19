You are working on a Windows clinical phenotyping task over staged synthetic MIMIC-IV style tables.

Use the staged data under `C:\Users\User\sa_aki_phenotyping\base\input` and the stable Python entry point `C:\Users\User\sa_aki_phenotyping\base\software\python.bat`.

Your job is to identify patients who developed sepsis-associated acute kidney injury (SA-AKI) during an ICU stay by operationalizing:
- Sepsis-3 onset
- KDIGO AKI staging
- the requirement that AKI begins within 7 days after sepsis onset during the same ICU stay

Visible raw data locations:
- Hospital tables: `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\hosp`
- ICU tables: `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\icu`
- Note tables: `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\note`

Important raw files you will likely need:
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\hosp\admissions.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\hosp\labevents.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\hosp\microbiologyevents.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\hosp\patients.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\icu\icustays.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\icu\chartevents.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\icu\outputevents.csv.gz`
- `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic\icu\datetimeevents.csv.gz`

What you must do:
1. Read the staged raw CSV tables directly from `C:\Users\User\sa_aki_phenotyping\base\input\mimic_synthetic`.
2. Determine which ICU patients satisfy the SA-AKI definition from the staged cohort.
3. Write exactly one CSV file to `C:\Users\User\sa_aki_phenotyping\base\output\sa_aki_patients.csv`.

Output rules:
- The file must be named exactly `sa_aki_patients.csv`.
- The header row must be exactly `subject_id`.
- Each subsequent row must contain one integer `subject_id`.
- Do not add any other columns, commentary, or sidecar outputs.
- Do not modify the staged input files and do not write outside `C:\Users\User\sa_aki_phenotyping\base\output`.
