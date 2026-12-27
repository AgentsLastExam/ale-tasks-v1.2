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

Extract features from the CT/mask pairs, fit a survival-risk model using the supplied training outcomes, and generate risk scores for the held-out patients in `prediction_ids.csv`. Choose your own pipeline, predictors and tuning; the final fit must be reproducible using the data-only recipe below. The predictors need not be the four features required for the extraction check. File or acquisition metadata alone are not imaging predictors.

## Required Output

Write these files under `/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base/output`:

1. `features.csv` with the following columns. Aim to report all 420 patients in `clinical/train_clinical.csv` and `prediction_ids.csv`, one row per patient. If extraction fails for a patient, you may omit the row or leave values blank; either counts against the allowance below.
   - `PatientID`
   - `original_firstorder_Energy`
   - `original_shape_Compactness1`
   - `original_glrlm_GrayLevelNonUniformity`
   - `wavelet-HLH_glrlm_GrayLevelNonUniformity`

   These are the four features of the Aerts et al. 2014 radiomic signature, named as PyRadiomics names them. Compute them with PyRadiomics 3.1.0 from each patient's CT and mask (label 1), with the image types `Original` and `Wavelet` (PyRadiomics' default wavelet) and the settings `binWidth=25`, `resampledPixelSpacing=None` (no resampling), `normalize=False`, `preCrop=True`, `correctMask=True` and `geometryTolerance=0.001`; leave every other setting at PyRadiomics' default.
2. `risk_scores.csv` with one row for each held-out patient and columns:
   - `PatientID`
   - `risk_score`
3. `model.json` describing the final fit, **not** fitted coefficients, predictions or executable code.

Higher `risk_score` must mean higher predicted hazard / shorter survival. Do not use hidden test labels.

For either CSV, row and column order do not matter. Extra columns and a UTF-8 byte-order mark are accepted. `patient_id`, `PatientId` and `id` are also accepted as ID column names.

## Reproducing the model

The public fitter `/opt/radiomic_model.py` defines the recipe. You can run `python /opt/radiomic_model.py input output/model.json measurements.csv output/risk_scores.csv` from the task's `base/` directory. Supply **your own extraction** in place of `measurements.csv`: one row per patient with `PatientID` and finite values for every chosen predictor. This can be `output/features.csv` if it contains the needed measurements. No separate predictor table needs to be submitted. Alternatively use your own implementation.

Report the recipe's output as `risk_score`. If you use a different strictly increasing scale for `risk_score`, include the original recipe output in a finite `fitted_score` column in the same CSV. Save enough significant digits to preserve ordering and ties.

Use a UTF-8 JSON object (at most 256 KiB) with a `models` array of 1–8 objects and optional `combine`. Each object requires:

- `features`: 1–1024 distinct names. Choose PyRadiomics `original` or `wavelet-XYZ` features (`XYZ` is a three-letter L/H band) from firstorder, glcm, glrlm, glszm, gldm, ngtdm or original shape, using the extraction settings above. You can also use `mask_voxel_count`, `mask_volume_mm3` or `mask_centroid_x`, `mask_centroid_y`, `mask_centroid_z` (label 1 in the native mask, centroid in physical coordinates).
- `estimator`: choose `cox` or `weibull_aft` (lifelines), `coxph`, `coxnet`, `boosting` or `forest` (scikit-survival), or `residual_ridge` (ridge fit to null-model martingale residuals). Every component is fitted on the training cohort. No patient-specific recipe inputs are accepted.

Optional per-model fields:

- `transform`: `identity` (default), `log` (positive values), `log1p` (subtract the negative training minimum, if any, then clip below zero before transformation), `signed_log1p` (preserve the sign and transform the magnitude), or `asinh`. Constant training columns are dropped. `standardize: true` applies training means and population standard deviations.
- `penalty` for non-tree estimators; `l1_ratio` for `cox`, `coxnet` or `weibull_aft`; `ties` (`breslow` or `efron`) for `coxph`. `trees`, `depth` and `seed` for tree models; `learning_rate` for boosting, `min_leaf` for forests. See the public fitter for defaults and numeric bounds.
- `standardize_output: true` centers and scales a component's predictions by the mean and population standard deviation of its training predictions. Positive `weight` defaults to 1. `combine` at the top level is `mean` (default), `standardized` or `rank`: average fitted scores, standardized scores or midranks across the held-out cohort with these weights.

For example, the structure with placeholders is `{"models":[{"estimator":"<name>","features":["<predictor>"]}]}`. For repeated experiments you can import the fitter and call `predict(recipe, input_path, table)` with a `pathlib.Path` and a complete patient-to-feature dictionary of your own extractions. The verifier uses **only its own** predictor values. Keep full precision for model inputs: the 1% extraction allowance does not relax the fit check. A single fit with the final settings suffices; no tuning history or model binary is required. The final extraction and refit must be reproducible within two hours on 4 CPUs and 15 GiB RAM.

## Evaluation

The reward is 1 if all three checks pass and 0 otherwise.

- `features.csv`: all four values must be finite and each within 1% of the corresponding reference value for a patient to match. At least 378 of 420 patients (90%) must match. Missing patients, blank or invalid values and out-of-tolerance values share a single allowance of 42 nonmatching patients. Extra IDs do not count toward coverage. Duplicate IDs or missing required columns fail the check.
- `risk_scores.csv`: exactly one finite score for each of the 210 held-out patients, with no extra IDs. The unrounded Harrell concordance index (C-index) must be at least 0.55. Over all pairs whose survival times differ and where the patient with the shorter time died, this is the fraction in which that patient has the higher `risk_score`, with equal scores counting one half.
- `model.json`: independent fitting on the supplied training durations and event indicators with trusted imaging measurements must reproduce the `risk_score` ordering of **all** held-out patients, including ties. To distinguish a fit from a coincidentally identical ranking, `fitted_score` (or `risk_score` if absent) must also reproduce the fitted values up to an additive constant. After subtracting each series' value at the lowest fitted risk, the tolerance is 0.00001 times the fitted range. The verifier uses its reference extraction for the four signature columns and extracts any other predictors from clean input files. It does not run submitted programs.

The verifier also reports match counts, the C-index and its margin above or below the cutoff, and sensitivity to omitting one held-out patient at a time with the predictions fixed. These diagnostics do not change the reward; a pass is not a claim of clinical utility or superiority to another passing model.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
