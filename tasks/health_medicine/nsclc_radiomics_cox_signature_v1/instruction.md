You are building an Aerts-2014-style radiomic prognostic risk model for non-small-cell lung cancer.

## Input

Use the data under `/home/user/nsclc_radiomics_cox_signature_v1/base/input`:

- `images/` contains 422 lung CT NIfTI volumes (`.nii.gz`).
- `masks/` contains matched GTV-1 tumor segmentation masks for the usable cohort.
- `clinical/train_clinical.csv` contains survival labels for the training patients only.
- `prediction_ids.csv` lists held-out patients that need risk scores.
- `split.json` documents the fixed train/test split and the one excluded missing-mask case.
- `runtime_env/pyproject.toml` pins a Python 3.10-compatible scientific stack for this task.

## Task

Build any CPU-only radiomics survival pipeline you choose. You may use PyRadiomics, SimpleITK, lifelines, scikit-learn, pandas, and NumPy. Extract features from the CT/mask pairs, fit a Cox-style or other survival-risk model using the labeled training patients, and generate risk scores for the held-out patients in `prediction_ids.csv`.

## Required Output

Write exactly these files under `/home/user/nsclc_radiomics_cox_signature_v1/base/output`:

1. `risk_scores.csv` with one row for each held-out patient and columns:
   - `PatientID`
   - `risk_score`

Higher `risk_score` must mean higher predicted hazard / shorter survival. Do not use hidden test labels or modify input files. CPU time budget is 2 hours.
