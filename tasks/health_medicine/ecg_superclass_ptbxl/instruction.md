You are a computational precision health researcher working on staged ECG waveform data.

## Variant
`ptbxl_1386`: Single PTB-XL-derived diagnostic superclass benchmark slice with 1,386 anonymized ECG records.

## Your Task
Produce multilabel diagnostic superclass predictions for the staged WFDB ECG records.

## Input Files
- WFDB records directory: `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\records`
- Required ECG ID list: `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\record_ids.csv`
- Label glossary: `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\label_codebook.csv`
- Output template: `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\template_output.csv`

## Software
- Task-local command prompt helper: `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\software\open_input_cmd.bat`
- Baseline package installer: `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\software\install_baseline_python_packages.bat`
- You may use the system `python` on the VM, install additional open-source Python packages, and use publicly available pretrained open-source ECG models if needed

## What You Must Do
1. Read the staged ECG records from `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\records`.
2. Use `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\record_ids.csv` as the exact required output row set.
3. Use any CPU-feasible multilabel workflow you judge appropriate, including signal interpretation, feature engineering, classical ML, or pretrained open-source ECG models.
4. Write one CSV exactly to:
   `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\output\predictions.csv`

## Output Requirements
- The file must be named exactly `predictions.csv`
- The columns must be exactly:
  `ecg_id, NORM, MI, STTC, CD, HYP`
- Include exactly the ECG IDs from `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\input\record_ids.csv`
- Every label value must be binary: `0` or `1`
- Do not save extra files into `C:\Users\User\ecg_superclass_ptbxl\ptbxl_1386\output`

## Important Constraints
- Treat this as a multilabel problem; labels are not guaranteed to be mutually exclusive
- Use the staged task files as the source of truth for row set and schema
