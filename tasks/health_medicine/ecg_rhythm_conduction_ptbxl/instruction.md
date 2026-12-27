You are a computational precision health researcher working on staged ECG waveform data on Linux. The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, no GPU and no network. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

## Variant
`ptbxl_2263`: PTB-XL-derived rhythm/conduction benchmark slice with 1,117 anonymized ECG records, and a labelled PTB-XL training corpus from other patients.

## Your Task
Build a multilabel classifier for rhythm and conduction findings from the staged WFDB ECG records.

## Input Files
- WFDB records directory: `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/records` (12 leads, 10 s at 500 Hz)
- Required ECG ID list: `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/record_ids.csv`
- Label glossary: `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/label_codebook.csv`
- Output template: `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/template_output.csv`
- Labelled training records: `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/training`, PTB-XL 1.0.3 (CC BY 4.0, see `LICENSE.txt`) in its own layout, without any record of the patients whose ECGs you must classify: 20,486 records at 100 Hz (`records100/`) and 500 Hz (`records500/`), their metadata and SCP-ECG statements in `ptbxl_database.csv` (`scp_codes` maps each statement to its likelihood, 0 to 100), and the statement definitions in `scp_statements.csv`

## Labels
Each label is the SCP-ECG statement of the same name. A rhythm statement (`rhythm` = 1 in `scp_statements.csv`: SR, STACH, SBRAD, SARRH, AFIB, AFLT, PACE) makes its label positive whenever it is present, whatever its likelihood: PTB-XL mostly records 0, meaning unknown, for rhythm statements. A diagnostic statement (`diagnostic` = 1: CLBBB, CRBBB, LAFB, 1AVB, IRBBB, NORM) makes its label positive when its likelihood is above 50. The hidden labels of the staged records follow this rule, and the training records' labels follow from `ptbxl_database.csv` by the same rule.

## Software
`python` (Python 3.12) has NumPy 2.5.4, SciPy 1.18.1, pandas 3.1.1, Matplotlib 3.11.2, wfdb 5.0.0, scikit-learn 1.9.1, LightGBM 4.7.0, XGBoost 3.4.1, NeuroKit2 0.3.0, PyTorch 2.11.0 (CPU), tqdm, seaborn and psutil installed.

## What You Must Do
1. Read the staged ECG records from `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/records`.
2. Use `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/record_ids.csv` as the exact required output row set.
3. Predict the labels from the staged ECG waveforms using any CPU-feasible method, such as fixed rules, a fitted model or a combination of the two. Training is optional. Any labelled training data must come from the supplied training corpus.
4. Write one CSV exactly to:
   `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output/predictions.csv`

## Output Requirements
- The file must be named exactly `predictions.csv`
- The columns must be exactly:
  `ecg_id, SR, STACH, SBRAD, SARRH, AFIB, AFLT, PACE, CLBBB, CRBBB, LAFB, 1AVB, IRBBB, NORM`
- Include exactly the ECG IDs from `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/input/record_ids.csv`, one row each, in any order
- Every label value must be binary: `0` or `1`
- Keep working files outside `/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263/output`. Only `predictions.csv` is collected; other files do not affect the score.

## Scoring
All permitted methods are scored on the delivered predictions alone. A missing or invalid table earns zero. For a valid table, macro F1 is the mean of the 13 per-label F1 scores against the hidden labels:

`reward = clip((macro F1 − B) / (F_FULL − B), 0, 1)`

B is the macro F1 of predicting 1 for every label of every record, rounded to three decimal places. F_FULL = 0.79 is the reference solution's macro F1 rounded down to two decimals. The reference solution trains only on the supplied records on this machine in about half an hour.

Your macro F1 is not rounded before scaling. The final reward is rounded half-up to two decimals. The full-credit threshold applies to the average, not to each label. The verifier reports unrounded macro and per-label F1, the signed difference `macro F1 − F_FULL`, and true positives, false positives and false negatives per label for comparison, even when rewards tie.

## Important Constraints
- Treat this as a multilabel problem; labels are not guaranteed to be mutually exclusive
- Use the staged task files as the source of truth for row set and schema

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
