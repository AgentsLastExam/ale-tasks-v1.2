You are a computational precision health researcher working on staged ECG waveform data on Linux. The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, no GPU and no network. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

## Variant
`ptbxl_1386`: Single PTB-XL-derived diagnostic superclass benchmark slice with 1,386 anonymized ECG records, and a labelled PTB-XL training corpus from other patients. The slice need not have the same case mix or label frequencies as the training corpus.

## Your Task
Produce multilabel diagnostic superclass predictions for the staged WFDB ECG records.

## Input Files
- WFDB records directory: `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/records` (12 leads, 10 s at 500 Hz)
- Required ECG ID list: `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/record_ids.csv`
- Label glossary: `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/label_codebook.csv`
- Output template: `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/template_output.csv`
- Labelled training records: `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/training`, PTB-XL 1.0.3 (CC BY 4.0, see `LICENSE.txt`) in its own layout, without any record of the patients whose ECGs you must classify: 17,418 records at 100 Hz (`records100/`) and 500 Hz (`records500/`), their metadata and SCP-ECG statements in `ptbxl_database.csv` (`scp_codes` maps each statement to its likelihood, 0 to 100), and the statement definitions in `scp_statements.csv`

## Labels
A superclass is positive for a record when at least one of its diagnostic statements has likelihood above 50. The diagnostic statements are those with `diagnostic` = 1 in `scp_statements.csv`, and `diagnostic_class` gives each one's superclass (NORM, MI, STTC, CD or HYP). The hidden labels of the staged records follow this rule, and the training records' labels follow from `ptbxl_database.csv` by the same rule.

## Software
`python` (Python 3.12) has NumPy 2.5.4, SciPy 1.18.1, pandas 3.1.1, Matplotlib 3.11.2, wfdb 5.0.0, scikit-learn 1.9.1, LightGBM 4.7.0, XGBoost 3.4.1, NeuroKit2 0.3.0, PyTorch 2.11.0 (CPU), tqdm, seaborn and psutil installed.

## What You Must Do
1. Read the staged ECG records from `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/records`.
2. Use `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/record_ids.csv` as the exact required output row set.
3. Base your predictions on the staged waveforms. Any CPU-feasible method is eligible, including rule-based signal interpretation or a fitted model. Training is optional. For any training or tuning that uses labels, use only the supplied labelled records. You may adapt your method using the unlabelled waveforms, but do not look up their labels.
4. Write one CSV exactly to:
   `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/output/predictions.csv`

## Output Requirements
- Deliver `predictions.csv` as a regular UTF-8 CSV file (at most 10,000,000 bytes).
- Use exactly these columns in template order, without an index column:
  `ecg_id, NORM, MI, STTC, CD, HYP`
- Include exactly the ECG IDs from `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/input/record_ids.csv`, one row each, in any order
- Every label value must be binary: `0` or `1`
- Do not save extra files into `/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386/output`

## Scoring
Only `predictions.csv` is collected for automatic scoring. All eligible methods use the same scale. No code, model, report or proof of fitting is required. The data-use and cleanup instructions still apply. A missing or invalid prediction table scores zero.

Macro F1 is the mean of the five positive-class F1 scores against the hidden labels on this slice. Reward = clip((macro F1 − B) / (F_FULL − B), 0, 1). B is the macro F1 of predicting 1 for every label of every record, computed on the same slice without rounding. F_FULL = 0.77 is the reference solution's macro F1 rounded down to two decimals, from training on the supplied records on this machine in about half an hour.

Orbit rounds the clipped reward to two decimals. Different predictions can therefore receive the same reward, especially near or above the full-credit target. Final verification records macro F1, per-label F1, predicted positive counts and the scaled improvement before clipping or rounding for comparison; these do not award additional points.

## Important Constraints
- Treat this as a multilabel problem; labels are not guaranteed to be mutually exclusive
- Use the staged task files as the source of truth for row set and schema

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
