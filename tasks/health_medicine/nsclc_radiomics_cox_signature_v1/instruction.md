You are working on a Linux machine with 4 CPUs, no GPU and no network access.

You are building an Aerts-2014-style radiomic prognostic risk model for non-small-cell lung cancer.

## Input

Use the data under `/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/input`:

- `images/` contains 421 lung CT NIfTI volumes (`.nii.gz`).
- `masks/` contains matched GTV-1 tumor segmentation masks for the usable cohort.
- `clinical/train_clinical.csv` contains survival labels for the training patients only.
- `prediction_ids.csv` lists held-out patients that need risk scores.
- `split.json` documents the fixed train/test split and the one excluded missing-mask case.

## Software

`python` and `python3` (Python 3.12) have PyRadiomics 3.1.0, SimpleITK, lifelines, scikit-survival, scikit-learn, pandas, NumPy, SciPy and Matplotlib installed.

## Task

Build any CPU-only radiomics survival pipeline you choose. You may use PyRadiomics, SimpleITK, lifelines, scikit-learn, pandas, and NumPy. Extract features from the CT/mask pairs, fit a Cox-style or other survival-risk model using the labeled training patients, and generate risk scores for the held-out patients in `prediction_ids.csv`.

## Required Output

Write these files under `/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/output`:

1. `features.csv` with one row for each of the 420 patients in `clinical/train_clinical.csv` and `prediction_ids.csv` and columns:
   - `PatientID`
   - `original_firstorder_Energy`
   - `original_shape_Compactness1`
   - `original_glrlm_GrayLevelNonUniformity`
   - `wavelet-HLH_glrlm_GrayLevelNonUniformity`

   These are the four features of the Aerts et al. 2014 radiomic signature, named as PyRadiomics names them. Compute them with PyRadiomics 3.1.0 from each patient's CT and mask (label 1), with the image types `Original` and `Wavelet` (PyRadiomics' default wavelet) and the settings `binWidth=25`, `resampledPixelSpacing=None` (no resampling), `normalize=False`, `preCrop=True`, `correctMask=True` and `geometryTolerance=0.001`; leave every other setting at PyRadiomics' default.
2. `risk_scores.csv` with one row for each held-out patient and columns:
   - `PatientID`
   - `risk_score`

Higher `risk_score` must mean higher predicted hazard / shorter survival. Do not use hidden test labels.

## Evaluation

The task is passed when both checks below hold.

- `features.csv` is compared with a reference extraction with the settings above. A patient matches when each of its four values lies within 1% of the reference value, and at least 90% of the 420 patients must match.
- Your risk scores are compared with the hidden survival outcomes of the held-out patients by Harrell's concordance index (C-index): over all pairs of held-out patients whose survival times differ and where the patient with the shorter time died, the fraction in which that patient has the higher `risk_score`, with equal scores counting one half. The C-index must be at least 0.55. A `risk_scores.csv` that does not give exactly one finite `risk_score` for each patient in `prediction_ids.csv` fails.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
