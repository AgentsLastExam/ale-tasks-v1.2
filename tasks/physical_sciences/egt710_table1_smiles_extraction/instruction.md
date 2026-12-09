You are a medicinal chemistry researcher extracting a structure-activity table on Linux. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network.

## Your Task
Use the uploaded paper PDF to reconstruct the nine compounds in **Table 1** and produce a CSV with validated SMILES strings.

## Input Files
- Paper PDF: `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/input/source_paper.pdf`

## Software
- The SMILES validator is Ketcher 3.18.0, EPAM's structure editor, served on this machine at
  `http://127.0.0.1:8089/index.html`; open it in Firefox with
  `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/software/open_checker.sh`
- PDF viewer `evince` and image viewer `eog` on the desktop; poppler's `pdftoppm`, `pdftotext`, `pdfinfo` and `pdfimages`, and `xclip` for the clipboard, on PATH
- Python 3.12 as `python` with RDKit (InChI included), PyMuPDF (`import pymupdf`, or the older `import fitz`), Pillow, NumPy, SciPy, pandas and Matplotlib

## What You Must Do
1. Open `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/input/source_paper.pdf`
2. Locate Table 1 in the paper titled:
   `Discovery of EGT710, an Oral Nonpeptidomimetic Reversible Covalent SARS-CoV-2 Main Protease Inhibitor`
3. Extract compounds `1` through `9`
4. Reconstruct and validate each compound's SMILES string using Ketcher
5. Save a CSV exactly to:
   `/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1/output/submission.csv`

## Output Requirements
- The file must be a CSV
- The columns must be exactly, in this order:
  `Compound_ID,SMILES,IC50_uM,Solubility_mM`
- Include exactly one row each for compound IDs `1,2,3,4,5,6,7,8,9`
- Only `output/submission.csv` is graded; scratch files may stay where you like

## Evaluation
- Rows are matched by `Compound_ID`
- `SMILES` is checked by chemical identity, not raw string equality
- `IC50_uM` and `Solubility_mM` must match the reference values.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
