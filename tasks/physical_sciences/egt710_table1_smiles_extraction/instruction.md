You are a medicinal chemistry researcher extracting a structure-activity table.

## Your Task
Use the uploaded paper PDF to reconstruct the nine compounds in **Table 1** and produce a CSV with validated SMILES strings.

## Input Files
- Paper PDF: `C:\Users\User\egt710_table1_smiles_extraction\table1\input\source_paper.pdf`

## Software
- Launch the mandated SMILES validator from: `C:\Users\User\egt710_table1_smiles_extraction\table1\software\ChemInfo.url`
- The shortcut opens the ChemInfo SMILES Generator & Checker:
  `https://www.cheminfo.org/flavor/malaria/Utilities/SMILES_generator___checker/index.html`

## What You Must Do
1. Open `C:\Users\User\egt710_table1_smiles_extraction\table1\input\source_paper.pdf`
2. Locate Table 1 in the paper titled:
   `Discovery of EGT710, an Oral Nonpeptidomimetic Reversible Covalent SARS-CoV-2 Main Protease Inhibitor`
3. Extract compounds `1` through `9`
4. Reconstruct and validate each compound's SMILES string using ChemInfo
5. Save a CSV exactly to:
   `C:\Users\User\egt710_table1_smiles_extraction\table1\output\submission.csv`

## Output Requirements
- The file must be CSV
- The columns must be exactly:
  `Compound_ID,SMILES,IC50_uM,Solubility_mM`
- Include exactly one row each for compound IDs `1,2,3,4,5,6,7,8,9`
- Do not save extra files

## Evaluation
- Rows are matched by `Compound_ID`
- `SMILES` is checked by chemical identity, not raw string equality
- `IC50_uM` and `Solubility_mM` must match the reference values
