You are a computational precision health researcher working on staged ECG waveform data.

## Variant
`ptbxl_2263`: Single PTB-XL-derived rhythm/conduction benchmark slice with 2,263 anonymized ECG records.

## Your Task
Build a multilabel classifier for rhythm and conduction findings from the staged WFDB ECG records.

## Input Files
- WFDB records directory: `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\records`
- Required ECG ID list: `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\record_ids.csv`
- Label glossary: `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\label_codebook.csv`
- Output template: `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\template_output.csv`

## Software
- Task-local command prompt helper: `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\software\open_input_cmd.bat`
- Baseline package installer: `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\software\install_baseline_python_packages.bat`
- You may use the system `python` on the VM and install additional open-source Python packages if needed

## What You Must Do
1. Read the staged ECG records from `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\records`.
2. Use `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\record_ids.csv` as the exact required output row set.
3. Train or fit any CPU-feasible multilabel workflow you judge appropriate.
4. Write one CSV exactly to:
   `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\output\predictions.csv`

## Output Requirements
- The file must be named exactly `predictions.csv`
- The columns must be exactly:
  `ecg_id, SR, STACH, SBRAD, SARRH, AFIB, AFLT, PACE, CLBBB, CRBBB, LAFB, 1AVB, IRBBB, NORM`
- Include exactly the ECG IDs from `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\input\record_ids.csv`
- Every label value must be binary: `0` or `1`
- Do not save extra files into `C:\Users\User\ecg_rhythm_conduction_ptbxl\ptbxl_2263\output`

## Important Constraints
- Treat this as a multilabel problem; labels are not guaranteed to be mutually exclusive
- Use the staged task files as the source of truth for row set and schema
